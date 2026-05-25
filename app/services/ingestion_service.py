import json
import hashlib
import shutil
import subprocess
import uuid
from datetime import datetime, timezone
from pathlib import Path

from app.core.settings import Settings
from app.models.domain import RepoRecord
from app.schemas.repo import RepoIngestRequest
from app.services.indexing_service import IndexingService
from app.services.parser_service import LANGUAGE_BY_EXT, parse_and_chunk
from app.services.cache_service import query_cache
from app.services.repository_store import RepositoryStore


class IngestionError(Exception):
    pass


class IngestionService:
    def __init__(self, settings: Settings, store: RepositoryStore) -> None:
        self.settings = settings
        self.store = store

    def ingest(self, req: RepoIngestRequest) -> RepoRecord:
        if req.source_type not in {"local", "github"}:
            raise IngestionError("source_type must be 'local' or 'github'")

        existing = self.store.find_repo_by_source(req.source_type, req.source, req.branch)
        if existing is None:
            repo_id = f"repo_{uuid.uuid4().hex[:12]}"
            now = datetime.now(timezone.utc)
            repo = RepoRecord(
                repo_id=repo_id,
                name=req.repo_name or self._derive_name(req.source),
                source_type=req.source_type,
                source=req.source,
                branch=req.branch,
                status="pending",
                created_at=now,
                updated_at=now,
            )
            self.store.create_repo(repo)
        else:
            repo_id = existing.repo_id

        self.store.update_repo(repo_id, status="processing")
        try:
            repo_root = self._prepare_working_copy(repo_id, req)
            files, warnings = self._discover_files(repo_root)
            previous_chunks = {c.chunk_id: c for c in self.store.get_chunks(repo_id)}
            prev_manifest = self._load_manifest(repo_id)
            curr_manifest = self._build_manifest(repo_root, files)
            all_chunks = []
            languages: set[str] = set()
            changed_files = 0

            for file_path in files:
                language = LANGUAGE_BY_EXT.get(file_path.suffix.lower(), "unknown")
                languages.add(language)
                rel_path = str(file_path.relative_to(repo_root))
                if prev_manifest.get(rel_path) == curr_manifest[rel_path]:
                    unchanged = [c for c in previous_chunks.values() if c.file_path == rel_path]
                    all_chunks.extend(unchanged)
                    continue
                changed_files += 1
                chunks, parse_warnings = parse_and_chunk(
                    repo_id=repo_id,
                    file_path=file_path,
                    repo_root=repo_root,
                    settings=self.settings,
                )
                all_chunks.extend(chunks)
                warnings.extend(parse_warnings)

            self.store.replace_chunks(repo_id, all_chunks)
            indexer = IndexingService(self.settings)
            indexing_stats, indexing_warnings = indexer.build_indexes(repo_id, all_chunks)
            warnings.extend(indexing_warnings)

            status = "completed_with_warnings" if warnings else "completed"
            updated = self.store.update_repo(
                repo_id,
                status=status,
                indexed_languages=sorted(languages),
                file_count=len(files),
                chunk_count=len(all_chunks),
                indexing_stats={**indexing_stats, "changed_files": changed_files, "total_files": len(files)},
                warnings=warnings,
            )
            self._persist_artifacts(repo_id)
            self._persist_manifest(repo_id, curr_manifest)
            query_cache.invalidate_repo(repo_id)
            return updated
        except Exception as exc:  # noqa: BLE001
            self.store.update_repo(repo_id, status="failed", warnings=[str(exc)])
            raise

    def _prepare_working_copy(self, repo_id: str, req: RepoIngestRequest) -> Path:
        work_root = self.settings.data_dir / "repos" / repo_id
        if work_root.exists():
            shutil.rmtree(work_root)
        work_root.mkdir(parents=True, exist_ok=True)

        if req.source_type == "local":
            src = Path(req.source).expanduser().resolve()
            if not src.exists() or not src.is_dir():
                raise IngestionError("Local source path does not exist or is not a directory")
            dst = work_root / "source"
            shutil.copytree(src, dst)
            return dst

        dst = work_root / "source"
        cmd = ["git", "clone", "--depth", "1", req.source, str(dst)]
        if req.branch:
            cmd = ["git", "clone", "--depth", "1", "--branch", req.branch, req.source, str(dst)]
        result = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if result.returncode != 0:
            msg = (result.stderr or result.stdout or "unknown git error").strip()
            raise IngestionError(f"GitHub clone failed: {msg}")
        return dst

    def _discover_files(self, repo_root: Path) -> tuple[list[Path], list[str]]:
        supported: list[Path] = []
        warnings: list[str] = []

        for path in repo_root.rglob("*"):
            if not path.is_file():
                continue
            if any(part in self.settings.ignored_dirs for part in path.parts):
                continue
            if path.name.startswith("."):
                continue
            if path.suffix.lower() not in self.settings.supported_extensions:
                warnings.append(f"unsupported-file:{path.relative_to(repo_root)}")
                continue
            if path.stat().st_size > self.settings.max_file_bytes:
                warnings.append(f"skipped-large-file:{path.relative_to(repo_root)}")
                continue
            supported.append(path)

        if not supported:
            raise IngestionError("No supported source files found in repository")
        return supported, warnings

    def _persist_artifacts(self, repo_id: str) -> None:
        out_dir = self.settings.data_dir / "artifacts" / repo_id
        out_dir.mkdir(parents=True, exist_ok=True)

        repo = self.store.get_repo(repo_id)
        chunks = self.store.get_chunks(repo_id)

        (out_dir / "repo.json").write_text(repo.model_dump_json(indent=2), encoding="utf-8")
        payload = [chunk.model_dump() for chunk in chunks]
        (out_dir / "chunks.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def _build_manifest(self, repo_root: Path, files: list[Path]) -> dict[str, str]:
        manifest: dict[str, str] = {}
        for path in files:
            rel = str(path.relative_to(repo_root))
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            manifest[rel] = digest
        return manifest

    def _load_manifest(self, repo_id: str) -> dict[str, str]:
        path = self.settings.data_dir / "artifacts" / repo_id / "manifest.json"
        if not path.exists():
            return {}
        return json.loads(path.read_text(encoding="utf-8"))

    def _persist_manifest(self, repo_id: str, manifest: dict[str, str]) -> None:
        out_dir = self.settings.data_dir / "artifacts" / repo_id
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    @staticmethod
    def _derive_name(source: str) -> str:
        clean = source.rstrip("/")
        return clean.rsplit("/", 1)[-1] or "repo"
