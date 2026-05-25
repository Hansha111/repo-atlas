from fastapi import APIRouter, Depends

from app.core.settings import Settings, get_settings
from app.services.cache_service import query_cache
from app.services.metrics_service import ops_metrics

router = APIRouter(prefix="/api/v1/ops", tags=["operations"])


@router.get("/metrics")
def get_ops_metrics(settings: Settings = Depends(get_settings)) -> dict:
    core = ops_metrics.snapshot()
    alerts = {
        "error_budget_burn": core["fail_rate"] > settings.error_budget_max_fail_rate,
        "query_p95_breach": core["query_p95_ms"] > settings.query_p95_target_ms,
        "retrieval_p95_breach": core["retrieval_p95_ms"] > settings.retrieval_p95_target_ms,
    }
    runbook = {
        "error_budget_burn": "Inspect recent query failures and timeout_count; tighten timeouts or rollback recent retrieval changes.",
        "query_p95_breach": "Inspect cache hit rate and context budget; reduce top_k or optimize retrieval path.",
        "retrieval_p95_breach": "Inspect vector/BM25 artifact size and candidate limits; tune query_vector_top_k/query_keyword_top_k.",
    }
    return {
        "metrics": core,
        "cache": {
            "enabled": settings.cache_enabled,
            "hits": query_cache.hits,
            "misses": query_cache.misses,
            "hit_rate": round(query_cache.hit_rate, 4),
            "ttl_seconds": query_cache.ttl_seconds,
        },
        "alerts": alerts,
        "runbook": runbook,
    }

