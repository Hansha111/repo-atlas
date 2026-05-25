import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException

from app.models.domain import SessionRecord
from app.schemas.session import QueryHistoryItem, SessionCreateRequest, SessionResponse
from app.services.repository_store import store

router = APIRouter(prefix="/api/v1/sessions", tags=["sessions"])


@router.post("", response_model=SessionResponse)
def create_session(req: SessionCreateRequest) -> SessionResponse:
    session = SessionRecord(
        session_id=f"ses_{uuid.uuid4().hex[:12]}",
        name=req.name.strip(),
        created_at=datetime.now(timezone.utc),
    )
    store.create_session(session)
    return SessionResponse(
        session_id=session.session_id,
        name=session.name,
        created_at=session.created_at.isoformat(),
    )


@router.get("", response_model=list[SessionResponse])
def list_sessions() -> list[SessionResponse]:
    sessions = store.list_sessions()
    return [
        SessionResponse(
            session_id=item.session_id,
            name=item.name,
            created_at=item.created_at.isoformat(),
        )
        for item in sessions
    ]


@router.get("/{session_id}/history", response_model=list[QueryHistoryItem])
def get_session_history(session_id: str) -> list[QueryHistoryItem]:
    if store.get_session(session_id) is None:
        raise HTTPException(status_code=404, detail="Session not found")
    history = store.get_query_history(session_id)
    return [
        QueryHistoryItem(
            query_id=item.query_id,
            repo_id=item.repo_id,
            question=item.question,
            answer=item.answer,
            retrieval_confidence=item.retrieval_confidence,
            latency_ms=item.latency_ms,
            created_at=item.created_at.isoformat(),
        )
        for item in history
    ]

