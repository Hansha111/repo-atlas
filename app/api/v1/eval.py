from fastapi import APIRouter, Depends, HTTPException

from app.core.settings import Settings, get_settings
from app.schemas.eval import EvalRequest, EvalResponse
from app.services.evaluation_service import EvaluationService
from app.services.query_service import QueryError, QueryTimeoutError
from app.services.repository_store import store

router = APIRouter(prefix="/api/v1", tags=["evaluation"])


def get_evaluation_service(settings: Settings = Depends(get_settings)) -> EvaluationService:
    return EvaluationService(settings=settings, store=store)


@router.post("/eval", response_model=EvalResponse)
def run_evaluation(
    req: EvalRequest,
    svc: EvaluationService = Depends(get_evaluation_service),
) -> EvalResponse:
    try:
        return svc.run(repo_id=req.repo_id, cases=req.cases, top_k=req.top_k)
    except QueryTimeoutError as exc:
        raise HTTPException(status_code=504, detail={"message": str(exc), "code": "llm_timeout"}) from exc
    except (QueryError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

