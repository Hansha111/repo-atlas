from fastapi import APIRouter, Depends, HTTPException

from app.core.settings import Settings, get_settings
from app.schemas.repo import RepoIngestRequest, RepoIngestResponse, RepoStatusResponse
from app.services.ingestion_service import IngestionError, IngestionService
from app.services.repository_store import store

router = APIRouter(prefix="/api/v1/repos", tags=["repos"])


def get_ingestion_service(settings: Settings = Depends(get_settings)) -> IngestionService:
    return IngestionService(settings=settings, store=store)


@router.post("/ingest", response_model=RepoIngestResponse)
def ingest_repository(
    req: RepoIngestRequest,
    svc: IngestionService = Depends(get_ingestion_service),
) -> RepoIngestResponse:
    try:
        repo = svc.ingest(req)
    except IngestionError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return RepoIngestResponse(
        repo_id=repo.repo_id,
        status=repo.status,
        message="Ingestion completed" if repo.status.startswith("completed") else "Ingestion finished",
        stats={
            "indexed_languages": repo.indexed_languages,
            "file_count": repo.file_count,
            "chunk_count": repo.chunk_count,
            "warnings_count": len(repo.warnings),
            "indexing": repo.indexing_stats,
        },
    )


@router.get("/{repo_id}", response_model=RepoStatusResponse)
def get_repo_status(repo_id: str) -> RepoStatusResponse:
    repo = store.get_repo(repo_id)
    if repo is None:
        raise HTTPException(status_code=404, detail="Repository not found")

    return RepoStatusResponse(
        repo_id=repo.repo_id,
        status=repo.status,
        indexed_languages=repo.indexed_languages,
        file_count=repo.file_count,
        chunk_count=repo.chunk_count,
        indexing_stats=repo.indexing_stats,
        warnings=repo.warnings,
        created_at=repo.created_at.isoformat(),
    )
