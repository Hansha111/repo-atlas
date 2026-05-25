from pydantic import BaseModel, Field


class EvalCase(BaseModel):
    question: str
    expected_files: list[str] = Field(default_factory=list)


class EvalRequest(BaseModel):
    repo_id: str
    cases: list[EvalCase]
    top_k: int = 5


class EvalCaseResult(BaseModel):
    question: str
    precision_at_k: float
    recall_at_k: float
    hit: bool
    warnings: list[str] = Field(default_factory=list)


class EvalSummary(BaseModel):
    total_cases: int
    hit_rate: float
    mean_precision_at_k: float
    mean_recall_at_k: float
    low_confidence_rate: float
    citation_coverage: float


class EvalResponse(BaseModel):
    repo_id: str
    top_k: int
    summary: EvalSummary
    results: list[EvalCaseResult]
    report_path: str

