from dataclasses import dataclass

from app.core.settings import Settings
from app.models.domain import QueryTraceRecord


@dataclass
class AnswerResult:
    answer: str
    model: str
    warnings: list[str]


class AnswerService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def generate(
        self,
        *,
        question: str,
        context_items: list[dict],
        memory: list[QueryTraceRecord],
        confidence: float,
    ) -> AnswerResult:
        model = f"{self.settings.llm_provider}:{self.settings.hf_model_id}"
        warnings: list[str] = []
        if not context_items or confidence < self.settings.query_low_confidence_threshold:
            return AnswerResult(
                answer=(
                    "I do not have enough reliable repository evidence to answer that. "
                    "Try asking with a more specific file, symbol, or workflow name."
                ),
                model=model,
                warnings=warnings,
            )

        if not self.settings.hf_api_token:
            warnings.append("llm-fallback:missing-huggingface-token")
            return AnswerResult(
                answer=self._fallback_answer(question=question, context_items=context_items),
                model=model,
                warnings=warnings,
            )

        prompt = self.build_prompt(question=question, context_items=context_items, memory=memory)
        try:
            answer = self._invoke_huggingface(prompt).strip()
        except Exception as exc:  # noqa: BLE001
            warnings.append(f"llm-fallback:huggingface-error:{type(exc).__name__}")
            return AnswerResult(
                answer=self._fallback_answer(question=question, context_items=context_items),
                model=model,
                warnings=warnings,
            )

        if not answer:
            warnings.append("llm-fallback:empty-answer")
            answer = self._fallback_answer(question=question, context_items=context_items)
        return AnswerResult(answer=answer, model=model, warnings=warnings)

    def build_prompt(
        self,
        *,
        question: str,
        context_items: list[dict],
        memory: list[QueryTraceRecord],
    ) -> str:
        memory_block = "\n".join(
            f"User: {item.question}\nAssistant: {item.answer}" for item in memory[-self.settings.chat_memory_window :]
        )
        context_block = "\n\n".join(
            (
                f"Source: {item['metadata']['file_path']}:{item['metadata']['start_line']}-"
                f"{item['metadata']['end_line']}\n{item['document']}"
            )
            for item in context_items
        )
        return (
            "You are RepoAtlas, a repository-aware RAG assistant.\n"
            "Answer only from the repository evidence below.\n"
            "Cite files and line ranges for concrete claims.\n"
            "If the evidence is insufficient, say so clearly.\n"
            "Do not paste large code blocks in the prose answer; code is shown separately.\n\n"
            f"Conversation memory:\n{memory_block or 'No previous turns.'}\n\n"
            f"Repository evidence:\n{context_block}\n\n"
            f"Question: {question}\n"
            "Answer:"
        )

    def _invoke_huggingface(self, prompt: str) -> str:
        try:
            from langchain_core.prompts import PromptTemplate
            from langchain_huggingface import HuggingFaceEndpoint
        except ImportError as exc:
            raise RuntimeError("LangChain Hugging Face dependencies are not installed") from exc

        template = PromptTemplate.from_template("{prompt}")
        llm = HuggingFaceEndpoint(
            repo_id=self.settings.hf_model_id,
            huggingfacehub_api_token=self.settings.hf_api_token,
            max_new_tokens=self.settings.llm_max_new_tokens,
            temperature=self.settings.llm_temperature,
            return_full_text=False,
        )
        chain = template | llm
        return str(chain.invoke({"prompt": prompt}))

    @staticmethod
    def _fallback_answer(*, question: str, context_items: list[dict]) -> str:
        top = context_items[0]
        location = f"{top['metadata']['file_path']}:{top['metadata']['start_line']}-{top['metadata']['end_line']}"
        return (
            f"Based on the retrieved repository evidence, the strongest match for '{question}' is in "
            f"{location}. Review the evidence panel for the exact code context."
        )
