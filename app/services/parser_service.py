import ast
from pathlib import Path

from app.core.settings import Settings
from app.models.domain import ChunkRecord


LANGUAGE_BY_EXT = {
    ".py": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".java": "java",
    ".go": "go",
    ".rs": "rust",
    ".c": "c",
    ".h": "c",
    ".cpp": "cpp",
    ".hpp": "cpp",
}


def parse_and_chunk(
    *,
    repo_id: str,
    file_path: Path,
    repo_root: Path,
    settings: Settings,
) -> tuple[list[ChunkRecord], list[str]]:
    warnings: list[str] = []
    text = file_path.read_text(encoding="utf-8", errors="replace")
    language = LANGUAGE_BY_EXT.get(file_path.suffix.lower(), "unknown")
    rel_path = str(file_path.relative_to(repo_root))

    if language == "python":
        try:
            tree = ast.parse(text)
            chunks = _python_chunks(repo_id, rel_path, text, tree)
            if chunks:
                return chunks, warnings
        except SyntaxError as exc:
            warnings.append(f"parse-degraded:{rel_path}: {exc.msg}")

    warnings.append(f"parse-degraded:{rel_path}: fallback line window chunking")
    return _fallback_chunks(repo_id, rel_path, language, text, settings.fallback_chunk_lines), warnings


def _python_chunks(repo_id: str, rel_path: str, text: str, tree: ast.Module) -> list[ChunkRecord]:
    lines = text.splitlines()
    chunks: list[ChunkRecord] = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        start = getattr(node, "lineno", None)
        end = getattr(node, "end_lineno", None)
        if start is None or end is None:
            continue
        snippet = "\n".join(lines[start - 1 : end]).strip()
        if not snippet:
            continue
        symbol_type = "class" if isinstance(node, ast.ClassDef) else "function"
        chunks.append(
            ChunkRecord(
                chunk_id=f"{repo_id}:{rel_path}:{start}:{end}",
                repo_id=repo_id,
                file_path=rel_path,
                language="python",
                symbol_type=symbol_type,
                symbol_name=node.name,
                start_line=start,
                end_line=end,
                content=snippet,
                metadata={"parser": "python-ast"},
            )
        )
    return chunks


def _fallback_chunks(repo_id: str, rel_path: str, language: str, text: str, window: int) -> list[ChunkRecord]:
    lines = text.splitlines()
    chunks: list[ChunkRecord] = []
    if not lines:
        return chunks
    for start in range(0, len(lines), window):
        end = min(start + window, len(lines))
        snippet = "\n".join(lines[start:end]).strip()
        if not snippet:
            continue
        s_line = start + 1
        e_line = end
        chunks.append(
            ChunkRecord(
                chunk_id=f"{repo_id}:{rel_path}:{s_line}:{e_line}",
                repo_id=repo_id,
                file_path=rel_path,
                language=language,
                symbol_type="window",
                symbol_name=None,
                start_line=s_line,
                end_line=e_line,
                content=snippet,
                metadata={"parser": "fallback-window"},
            )
        )
    return chunks
