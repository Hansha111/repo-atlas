from pydantic import BaseModel, Field


class SessionCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class SessionResponse(BaseModel):
    session_id: str
    name: str
    created_at: str


class QueryHistoryItem(BaseModel):
    query_id: str
    repo_id: str
    question: str
    answer: str
    retrieval_confidence: float
    latency_ms: int
    created_at: str

