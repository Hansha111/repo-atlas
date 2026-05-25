import hashlib
import json
import math
from collections import Counter
from pathlib import Path
from re import findall

from app.core.settings import Settings
from app.models.domain import ChunkRecord


class IndexingService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def build_indexes(self, repo_id: str, chunks: list[ChunkRecord]) -> tuple[dict, list[str]]:
        warnings: list[str] = []
        embeddings, emb_warnings = self._build_embeddings(chunks)
        warnings.extend(emb_warnings)
        bm25 = self._build_bm25(chunks)

        self._persist_vector_collection(repo_id, chunks, embeddings)
        self._persist_bm25(repo_id, bm25)

        return (
            {
                "embedding_model": self.settings.embedding_model,
                "embedding_dimensions": self.settings.embedding_dimensions,
                "embedded_chunks": len(embeddings),
                "failed_embeddings": len(emb_warnings),
                "bm25_docs": bm25["doc_count"],
                "bm25_avg_doc_len": bm25["avg_doc_len"],
            },
            warnings,
        )

    def _build_embeddings(self, chunks: list[ChunkRecord]) -> tuple[list[list[float]], list[str]]:
        vectors: list[list[float]] = []
        warnings: list[str] = []
        for chunk in chunks:
            try:
                vectors.append(self._hash_embedding(chunk.content))
            except Exception as exc:  # noqa: BLE001
                warnings.append(f"embedding-failed:{chunk.chunk_id}:{exc}")
        return vectors, warnings

    def embed_text(self, text: str) -> list[float]:
        return self._hash_embedding(text)

    def _hash_embedding(self, text: str) -> list[float]:
        dim = self.settings.embedding_dimensions
        digest = hashlib.sha256(text.encode("utf-8", errors="replace")).digest()
        values = []
        for i in range(dim):
            b = digest[i % len(digest)]
            values.append((b / 255.0) * 2.0 - 1.0)
        norm = math.sqrt(sum(v * v for v in values)) or 1.0
        return [v / norm for v in values]

    def _build_bm25(self, chunks: list[ChunkRecord]) -> dict:
        tokenized_docs = [self._tokenize(chunk.content) for chunk in chunks]
        doc_count = len(tokenized_docs)
        lengths = [len(doc) for doc in tokenized_docs]
        avg_doc_len = (sum(lengths) / doc_count) if doc_count else 0.0

        df: Counter[str] = Counter()
        tf_by_doc: dict[str, dict[str, int]] = {}
        for chunk, doc in zip(chunks, tokenized_docs):
            freqs = Counter(doc)
            tf_by_doc[chunk.chunk_id] = dict(freqs)
            df.update(freqs.keys())

        idf = {
            term: math.log(1.0 + ((doc_count - freq + 0.5) / (freq + 0.5)))
            for term, freq in df.items()
        }

        return {
            "doc_count": doc_count,
            "avg_doc_len": avg_doc_len,
            "doc_lengths": {chunk.chunk_id: len(doc) for chunk, doc in zip(chunks, tokenized_docs)},
            "tf": tf_by_doc,
            "idf": idf,
        }

    def _persist_vector_collection(
        self,
        repo_id: str,
        chunks: list[ChunkRecord],
        embeddings: list[list[float]],
    ) -> None:
        out_dir = self.settings.data_dir / "indexes" / repo_id
        out_dir.mkdir(parents=True, exist_ok=True)
        payload = {
            "collection": repo_id,
            "backend": "chroma-compatible-json",
            "embedding_model": self.settings.embedding_model,
            "dimension": self.settings.embedding_dimensions,
            "items": [
                {
                    "id": chunk.chunk_id,
                    "embedding": embedding,
                    "metadata": {
                        "repo_id": chunk.repo_id,
                        "file_path": chunk.file_path,
                        "language": chunk.language,
                        "start_line": chunk.start_line,
                        "end_line": chunk.end_line,
                    },
                    "document": chunk.content,
                }
                for chunk, embedding in zip(chunks, embeddings)
            ],
        }
        (out_dir / "chroma_collection.json").write_text(json.dumps(payload), encoding="utf-8")

    def _persist_bm25(self, repo_id: str, bm25: dict) -> None:
        out_dir = self.settings.data_dir / "indexes" / repo_id
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "bm25_index.json").write_text(json.dumps(bm25), encoding="utf-8")

    @staticmethod
    def _tokenize(text: str) -> list[str]:
        return findall(r"[A-Za-z_][A-Za-z0-9_]*", text.lower())
