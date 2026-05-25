from fastapi import FastAPI

from app.api.v1.eval import router as eval_router
from app.api.v1.ops import router as ops_router
from app.api.v1.query import router as query_router
from app.api.v1.repos import router as repos_router
from app.api.v1.sessions import router as sessions_router
from app.api.ui import router as ui_router
from app.core.settings import get_settings
from app.services.repository_store import store

settings = get_settings()
store.load_from_artifacts(settings.data_dir)
app = FastAPI(title=settings.app_name, version=settings.app_version)


@app.get("/health")
def health() -> dict:
    return {
        "status": "ok",
        "version": settings.app_version,
        "dependencies": {
            "storage": "in-memory+artifact-hydration",
        },
    }


app.include_router(repos_router)
app.include_router(query_router)
app.include_router(eval_router)
app.include_router(ops_router)
app.include_router(sessions_router)
app.include_router(ui_router)
