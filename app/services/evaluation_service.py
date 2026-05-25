import json
from datetime import datetime, timezone

from app.core.settings import Settings
from app.schemas.eval import EvalCase, EvalCaseResult, EvalResponse, EvalSummary
from app.services.query_service import QueryService
from app.services.repository_store import RepositoryStore


class EvaluationService:
    def __init__(self, settings: Settings, store: RepositoryStore) -> None:
        self.settings = settings
        self.store = store
        self.query_service = QueryService(settings=settings, store=store)

    def run(self, repo_id: str, cases: list[EvalCase], top_k: int) -> EvalResponse:
        if not cases:
            raise ValueError("cases must not be empty")

        results: list[EvalCaseResult] = []
        hits = 0
        low_conf = 0
        citation_hits = 0
        p_total = 0.0
        r_total = 0.0

        for case in cases:
            response = self.query_service.ask(
                repo_id=repo_id,
                question=case.question,
                top_k=top_k,
                include_sources=True,
            )
            predicted = [src.file_path for src in response.sources]
            expected = case.expected_files
            expected_set = set(expected)
            predicted_set = set(predicted)
            intersection = predicted_set & expected_set

            precision = (len(intersection) / len(predicted_set)) if predicted_set else 0.0
            recall = (len(intersection) / len(expected_set)) if expected_set else 0.0
            hit = len(intersection) > 0

            if hit:
                hits += 1
            if "low-confidence-retrieval" in response.warnings:
                low_conf += 1
            if response.sources:
                citation_hits += 1

            p_total += precision
            r_total += recall
            results.append(
                EvalCaseResult(
                    question=case.question,
                    precision_at_k=round(precision, 4),
                    recall_at_k=round(recall, 4),
                    hit=hit,
                    warnings=response.warnings,
                )
            )

        n = len(cases)
        summary = EvalSummary(
            total_cases=n,
            hit_rate=round(hits / n, 4),
            mean_precision_at_k=round(p_total / n, 4),
            mean_recall_at_k=round(r_total / n, 4),
            low_confidence_rate=round(low_conf / n, 4),
            citation_coverage=round(citation_hits / n, 4),
        )

        report_path = self._persist_report(repo_id=repo_id, top_k=top_k, summary=summary, results=results)
        return EvalResponse(
            repo_id=repo_id,
            top_k=top_k,
            summary=summary,
            results=results,
            report_path=str(report_path),
        )

    def _persist_report(
        self,
        *,
        repo_id: str,
        top_k: int,
        summary: EvalSummary,
        results: list[EvalCaseResult],
    ) -> str:
        out_dir = self.settings.data_dir / "evaluation" / repo_id
        out_dir.mkdir(parents=True, exist_ok=True)
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        path = out_dir / f"report_{ts}.json"
        payload = {
            "repo_id": repo_id,
            "top_k": top_k,
            "summary": summary.model_dump(),
            "results": [item.model_dump() for item in results],
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        return str(path)

