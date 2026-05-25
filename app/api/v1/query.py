from fastapi import APIRouter, Depends, HTTPException

from app.core.settings import Settings, get_settings
from app.schemas.query import QueryRequest, QueryResponse
from app.services.query_service import QueryError, QueryService, QueryTimeoutError
from app.services.repository_store import store

router = APIRouter(prefix="/api/v1", tags=["query"])


def get_query_service(settings: Settings = Depends(get_settings)) -> QueryService:
    return QueryService(settings=settings, store=store)


@router.post("/query", response_model=QueryResponse)
def query_repository(
    req: QueryRequest,
    svc: QueryService = Depends(get_query_service),
) -> QueryResponse:
    try:
        return svc.ask(
            repo_id=req.repo_id,
            question=req.question,
            top_k=req.top_k,
            include_sources=req.include_sources,
            session_id=req.session_id,
        )
    except QueryTimeoutError as exc:
        raise HTTPException(
            status_code=504,
            detail={"message": str(exc), "code": "llm_timeout"},
        ) from exc
    except QueryError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
