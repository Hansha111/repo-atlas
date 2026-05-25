from pydantic import BaseModel, Field


class QueryRequest(BaseModel):
    repo_id: str
    question: str
    top_k: int | None = None
    include_sources: bool = True
    session_id: str | None = None


class QuerySource(BaseModel):
    chunk_id: str
    file_path: str
    start_line: int
    end_line: int
    score: float


class QueryCodeContext(BaseModel):
    chunk_id: str
    file_path: str
    start_line: int
    end_line: int
    code: str


class QueryResponse(BaseModel):
    answer: str
    sources: list[QuerySource] = Field(default_factory=list)
    code_context: list[QueryCodeContext] = Field(default_factory=list)
    retrieval_confidence: float
    latency_ms: int
    warnings: list[str] = Field(default_factory=list)
    model: str | None = None
    session_id: str | None = None
    message_id: str | None = None
