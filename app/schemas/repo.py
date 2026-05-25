from pydantic import BaseModel, Field


class RepoIngestRequest(BaseModel):
    source_type: str
    source: str
    branch: str | None = None
    repo_name: str | None = None


class RepoIngestResponse(BaseModel):
    repo_id: str
    status: str
    message: str
    stats: dict = Field(default_factory=dict)


class RepoStatusResponse(BaseModel):
    repo_id: str
    status: str
    indexed_languages: list[str] = Field(default_factory=list)
    file_count: int
    chunk_count: int
    indexing_stats: dict = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)
    created_at: str
