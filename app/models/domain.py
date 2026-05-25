from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


RepoStatus = Literal["pending", "processing", "completed", "completed_with_warnings", "failed"]


class ChunkRecord(BaseModel):
    chunk_id: str
    repo_id: str
    file_path: str
    language: str
    symbol_type: str
    symbol_name: str | None = None
    start_line: int
    end_line: int
    content: str
    metadata: dict = Field(default_factory=dict)


class RepoRecord(BaseModel):
    repo_id: str
    name: str
    source_type: Literal["local", "github"]
    source: str
    branch: str | None = None
    status: RepoStatus
    indexed_languages: list[str] = Field(default_factory=list)
    file_count: int = 0
    chunk_count: int = 0
    indexing_stats: dict = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class SessionRecord(BaseModel):
    session_id: str
    name: str
    created_at: datetime


class QueryTraceRecord(BaseModel):
    query_id: str
    session_id: str | None = None
    repo_id: str
    question: str
    answer: str
    retrieval_confidence: float
    latency_ms: int
    created_at: datetime
