import json
import time
import uuid
from datetime import datetime, timezone
from re import findall

from app.core.settings import Settings
from app.models.domain import QueryTraceRecord
from app.schemas.query import QueryCodeContext, QueryResponse, QuerySource
from app.services.answer_service import AnswerService
from app.services.cache_service import query_cache
from app.services.indexing_service import IndexingService
from app.services.metrics_service import ops_metrics
from app.services.repository_store import RepositoryStore


class QueryError(Exception):
    pass


class QueryTimeoutError(QueryError):
    pass


class QueryService:
    def __init__(self, settings: Settings, store: RepositoryStore) -> None:
        self.settings = settings
        self.store = store
        self.indexer = IndexingService(settings)
        self.answer_service = AnswerService(settings)
        query_cache.ttl_seconds = settings.cache_ttl_seconds
        self.cache = query_cache

    def ask(
        self,
        *,
        repo_id: str,
        question: str,
        top_k: int | None,
        include_sources: bool,
        session_id: str | None = None,
    ) -> QueryResponse:
        started = time.perf_counter()
        cache_key = (
            f"{repo_id}::{session_id or 'no-session'}::{self.settings.hf_model_id}::"
            f"{question.strip()}::{top_k or self.settings.query_default_top_k}::{int(include_sources)}"
        )
        if self.settings.cache_enabled:
            cached = self.cache.get(cache_key)
            if cached is not None:
                return cached
        if not question.strip():
            ops_metrics.record_query(latency_ms=0, success=False)
            raise QueryError("question must not be empty")
        repo = self.store.get_repo(repo_id)
        if repo is None:
            ops_metrics.record_query(latency_ms=0, success=False)
            raise QueryError("Unknown repository")
        if not repo.status.startswith("completed"):
            ops_metrics.record_query(latency_ms=0, success=False)
            raise QueryError("Repository not indexed yet")
        if session_id and self.store.get_session(session_id) is None:
            ops_metrics.record_query(latency_ms=0, success=False)
            raise QueryError("Unknown session")

        chunks = self.store.get_chunks(repo_id)
        if not chunks:
            ops_metrics.record_query(latency_ms=0, success=False)
            raise QueryError("Repository has no indexed chunks")

        retrieval_started = time.perf_counter()
        chroma_payload, bm25_payload = self._load_indexes(repo_id)
        candidate_count = top_k or self.settings.query_default_top_k

        vector_hits = self._vector_retrieve(question, chroma_payload, candidate_count)
        keyword_hits = self._keyword_retrieve(question, bm25_payload, candidate_count)
        merged = self._hybrid_merge(vector_hits, keyword_hits)
        reranked = self._rerank(question, merged, chroma_payload)
        retrieval_ms = int((time.perf_counter() - retrieval_started) * 1000)
        ops_metrics.record_retrieval(retrieval_ms)
        selected, truncation_warning = self._build_context(reranked, candidate_count, chroma_payload)

        warnings: list[str] = []
        if truncation_warning:
            warnings.append(truncation_warning)

        confidence = selected[0]["evidence_confidence"] if selected else 0.0
        if confidence < self.settings.query_low_confidence_threshold:
            warnings.append("low-confidence-retrieval")

        if (time.perf_counter() - started) * 1000 > self.settings.answer_timeout_ms:
            ops_metrics.record_timeout()
            ops_metrics.record_query(latency_ms=int((time.perf_counter() - started) * 1000), success=False)
            raise QueryTimeoutError("answer generation timed out")

        memory = self.store.get_query_history(session_id)[-self.settings.chat_memory_window :] if session_id else []
        answer_result = self.answer_service.generate(
            question=question,
            context_items=selected,
            memory=memory,
            confidence=confidence,
        )
        warnings.extend(answer_result.warnings)
        sources = []
        code_context = []
        if include_sources:
            sources = [
                QuerySource(
                    chunk_id=item["id"],
                    file_path=item["metadata"]["file_path"],
                    start_line=item["metadata"]["start_line"],
                    end_line=item["metadata"]["end_line"],
                    score=round(item["score"], 4),
                )
                for item in selected
            ]
            code_context = [
                QueryCodeContext(
                    chunk_id=item["id"],
                    file_path=item["metadata"]["file_path"],
                    start_line=item["metadata"]["start_line"],
                    end_line=item["metadata"]["end_line"],
                    code=item["document"],
                )
                for item in selected
            ]

        latency_ms = int((time.perf_counter() - started) * 1000)
        message_id = f"qry_{uuid.uuid4().hex[:12]}"
        response = QueryResponse(
            answer=answer_result.answer,
            sources=sources,
            code_context=code_context,
            retrieval_confidence=round(confidence, 4),
            latency_ms=latency_ms,
            warnings=warnings,
            model=answer_result.model,
            session_id=session_id,
            message_id=message_id,
        )
        ops_metrics.record_query(latency_ms=latency_ms, success=True)
        self.store.add_query_trace(
            QueryTraceRecord(
                query_id=message_id,
                session_id=session_id,
                repo_id=repo_id,
                question=question,
                answer=response.answer,
                retrieval_confidence=response.retrieval_confidence,
                latency_ms=response.latency_ms,
                created_at=datetime.now(timezone.utc),
            )
        )
        if self.settings.cache_enabled:
            self.cache.set(cache_key, response)
        return response

    def _load_indexes(self, repo_id: str) -> tuple[dict, dict]:
        base = self.settings.data_dir / "indexes" / repo_id
        chroma_file = base / "chroma_collection.json"
        bm25_file = base / "bm25_index.json"
        if not chroma_file.exists() or not bm25_file.exists():
            raise QueryError("Repository index artifacts missing")
        chroma_payload = json.loads(chroma_file.read_text(encoding="utf-8"))
        bm25_payload = json.loads(bm25_file.read_text(encoding="utf-8"))
        return chroma_payload, bm25_payload

    def _vector_retrieve(self, question: str, chroma_payload: dict, top_k: int) -> list[tuple[str, float]]:
        q_emb = self.indexer.embed_text(question)
        sims: list[tuple[str, float]] = []
        for item in chroma_payload.get("items", []):
            emb = item["embedding"]
            score = sum(a * b for a, b in zip(q_emb, emb))
            sims.append((item["id"], max(score, 0.0)))
        sims.sort(key=lambda x: x[1], reverse=True)
        return sims[: min(top_k, self.settings.query_vector_top_k)]

    def _keyword_retrieve(self, question: str, bm25_payload: dict, top_k: int) -> list[tuple[str, float]]:
        tokens = self._tokenize(question)
        tf = bm25_payload.get("tf", {})
        idf = bm25_payload.get("idf", {})
        doc_lengths = bm25_payload.get("doc_lengths", {})
        avg_doc_len = bm25_payload.get("avg_doc_len", 1.0) or 1.0
        k1 = 1.5
        b = 0.75

        scores: list[tuple[str, float]] = []
        for chunk_id, freqs in tf.items():
            dl = float(doc_lengths.get(chunk_id, 0))
            score = 0.0
            for token in tokens:
                f = float(freqs.get(token, 0))
                if f <= 0:
                    continue
                token_idf = float(idf.get(token, 0.0))
                denom = f + k1 * (1 - b + b * (dl / avg_doc_len))
                score += token_idf * ((f * (k1 + 1)) / denom)
            if score > 0:
                scores.append((chunk_id, score))

        scores.sort(key=lambda x: x[1], reverse=True)
        return scores[: min(top_k, self.settings.query_keyword_top_k)]

    def _hybrid_merge(
        self,
        vector_hits: list[tuple[str, float]],
        keyword_hits: list[tuple[str, float]],
    ) -> list[tuple[str, float]]:
        merged: dict[str, float] = {}
        for rank, (chunk_id, _) in enumerate(vector_hits, start=1):
            merged[chunk_id] = merged.get(chunk_id, 0.0) + (1.0 / (60 + rank))
        for rank, (chunk_id, _) in enumerate(keyword_hits, start=1):
            merged[chunk_id] = merged.get(chunk_id, 0.0) + (1.0 / (60 + rank))
        ordered = sorted(merged.items(), key=lambda x: x[1], reverse=True)
        return ordered

    def _rerank(self, question: str, merged: list[tuple[str, float]], chroma_payload: dict) -> list[dict]:
        items = {item["id"]: item for item in chroma_payload.get("items", [])}
        q_tokens = set(self._tokenize(question))
        rescored: list[dict] = []
        for chunk_id, base_score in merged:
            item = items.get(chunk_id)
            if item is None:
                continue
            d_tokens = set(self._tokenize(item["document"]))
            overlap = (len(q_tokens & d_tokens) / len(q_tokens)) if q_tokens else 0.0
            final = base_score + overlap
            rescored.append(
                {
                    "id": chunk_id,
                    "score": final,
                    "evidence_confidence": overlap,
                    "document": item["document"],
                    "metadata": item["metadata"],
                }
            )
        rescored.sort(key=lambda x: x["score"], reverse=True)
        return rescored

    def _build_context(self, reranked: list[dict], top_k: int, chroma_payload: dict) -> tuple[list[dict], str | None]:
        _ = chroma_payload
        selected: list[dict] = []
        budget = self.settings.query_context_char_budget
        used = 0
        warned = False
        for item in reranked:
            if len(selected) >= top_k:
                break
            snippet_len = len(item["document"])
            if used + snippet_len > budget:
                warned = True
                continue
            selected.append(item)
            used += snippet_len
        warning = "context-truncated-by-budget" if warned else None
        return selected, warning

    @staticmethod
    def _tokenize(text: str) -> list[str]:
        return findall(r"[A-Za-z_][A-Za-z0-9_]*", text.lower())
