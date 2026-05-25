from collections.abc import Iterable
from datetime import datetime, timezone
from pathlib import Path
import json

from app.models.domain import ChunkRecord, QueryTraceRecord, RepoRecord, SessionRecord


class RepositoryStore:
    def __init__(self) -> None:
        self._repos: dict[str, RepoRecord] = {}
        self._chunks: dict[str, list[ChunkRecord]] = {}
        self._sessions: dict[str, SessionRecord] = {}
        self._query_traces: list[QueryTraceRecord] = []

    def create_repo(self, repo: RepoRecord) -> None:
        self._repos[repo.repo_id] = repo
        self._chunks[repo.repo_id] = []

    def update_repo(self, repo_id: str, **changes: object) -> RepoRecord:
        repo = self._repos[repo_id]
        updated = repo.model_copy(update={**changes, "updated_at": datetime.now(timezone.utc)})
        self._repos[repo_id] = updated
        return updated

    def add_chunks(self, repo_id: str, chunks: Iterable[ChunkRecord]) -> None:
        self._chunks[repo_id].extend(chunks)

    def replace_chunks(self, repo_id: str, chunks: Iterable[ChunkRecord]) -> None:
        self._chunks[repo_id] = list(chunks)

    def get_repo(self, repo_id: str) -> RepoRecord | None:
        return self._repos.get(repo_id)

    def get_chunks(self, repo_id: str) -> list[ChunkRecord]:
        return self._chunks.get(repo_id, [])

    def find_repo_by_source(self, source_type: str, source: str, branch: str | None) -> RepoRecord | None:
        for repo in self._repos.values():
            if repo.source_type == source_type and repo.source == source and repo.branch == branch:
                return repo
        return None

    def load_from_artifacts(self, data_dir: Path) -> int:
        artifacts_dir = data_dir / "artifacts"
        if not artifacts_dir.exists():
            return 0

        loaded = 0
        for repo_dir in artifacts_dir.iterdir():
            if not repo_dir.is_dir():
                continue
            repo_file = repo_dir / "repo.json"
            chunks_file = repo_dir / "chunks.json"
            if not repo_file.exists() or not chunks_file.exists():
                continue
            try:
                repo = RepoRecord.model_validate_json(repo_file.read_text(encoding="utf-8"))
                chunk_payload = json.loads(chunks_file.read_text(encoding="utf-8"))
                chunks = [ChunkRecord.model_validate(item) for item in chunk_payload]
            except Exception:  # noqa: BLE001
                continue

            repo = self._normalize_loaded_repo(repo, chunks, data_dir)
            self._repos[repo.repo_id] = repo
            self._chunks[repo.repo_id] = chunks
            loaded += 1
        return loaded

    @staticmethod
    def _normalize_loaded_repo(repo: RepoRecord, chunks: list[ChunkRecord], data_dir: Path) -> RepoRecord:
        index_dir = data_dir / "indexes" / repo.repo_id
        has_indexes = (index_dir / "chroma_collection.json").exists() and (index_dir / "bm25_index.json").exists()
        changes: dict[str, object] = {}
        if repo.status == "processing" and chunks and has_indexes:
            changes["status"] = "completed_with_warnings" if repo.warnings else "completed"
        if repo.chunk_count != len(chunks):
            changes["chunk_count"] = len(chunks)
        if repo.file_count == 0 and chunks:
            changes["file_count"] = len({chunk.file_path for chunk in chunks})
        if not repo.indexed_languages and chunks:
            changes["indexed_languages"] = sorted({chunk.language for chunk in chunks})
        if changes:
            return repo.model_copy(update=changes)
        return repo

    def create_session(self, session: SessionRecord) -> None:
        self._sessions[session.session_id] = session

    def get_session(self, session_id: str) -> SessionRecord | None:
        return self._sessions.get(session_id)

    def list_sessions(self) -> list[SessionRecord]:
        return sorted(self._sessions.values(), key=lambda x: x.created_at, reverse=True)

    def add_query_trace(self, trace: QueryTraceRecord) -> None:
        self._query_traces.append(trace)

    def get_query_history(self, session_id: str) -> list[QueryTraceRecord]:
        return [trace for trace in self._query_traces if trace.session_id == session_id]


store = RepositoryStore()
