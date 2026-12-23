import re
from pathlib import Path

from codeagent.application.repository_discovery.models import RepositoryIndex
from codeagent.application.repository_discovery.sensitive_file_filter import (
    SensitiveFileFilter,
)

STOPWORDS = frozenset(
    {
        "the",
        "and",
        "for",
        "with",
        "that",
        "this",
        "from",
        "into",
        "fix",
        "add",
        "bug",
        "update",
        "create",
        "implement",
        "file",
        "files",
        "code",
        "task",
        "use",
        "using",
    }
)

RELATED_VOCABULARY: dict[str, frozenset[str]] = {
    "auth": frozenset(
        {
            "auth",
            "authentication",
            "login",
            "session",
            "token",
            "jwt",
            "oauth",
            "user",
            "users",
            "account",
            "middleware",
            "routes",
            "router",
            "user_service",
            "password",
            "permission",
            "permissions",
        }
    ),
    "authentication": frozenset(
        {
            "auth",
            "login",
            "session",
            "token",
            "jwt",
            "oauth",
            "user",
            "users",
            "middleware",
            "routes",
            "router",
            "user_service",
            "password",
        }
    ),
    "login": frozenset(
        {
            "auth",
            "authentication",
            "session",
            "token",
            "user",
            "routes",
            "middleware",
            "user_service",
        }
    ),
    "api": frozenset(
        {
            "api",
            "route",
            "routes",
            "router",
            "endpoint",
            "handler",
            "controller",
            "middleware",
            "app",
        }
    ),
    "endpoint": frozenset({"api", "route", "routes", "router", "handler", "controller", "app"}),
    "database": frozenset(
        {"db", "database", "model", "models", "repository", "schema", "query", "store", "migration"}
    ),
    "db": frozenset(
        {"db", "database", "model", "models", "repository", "schema", "query", "store", "migration"}
    ),
    "config": frozenset({"config", "settings", "options"}),
    "settings": frozenset({"config", "settings", "options"}),
    "test": frozenset({"test", "tests", "spec", "fixture", "conftest"}),
    "error": frozenset({"error", "errors", "exception", "handler", "retry", "policy"}),
}

SOURCE_EXTENSIONS = frozenset({".py", ".ts", ".tsx", ".js", ".jsx", ".go", ".rs", ".java"})
TEXT_CONTENT_EXTENSIONS = SOURCE_EXTENSIONS | frozenset(
    {".md", ".txt", ".json", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".sql"}
)
ENTRYPOINT_FILENAMES = frozenset(
    {"main.py", "app.py", "cli.py", "index.py", "__init__.py", "pyproject.toml", "readme.md"}
)


def _tokenize(text: str) -> set[str]:
    """Extract lowercase tokens splitting snake_case and camelCase identifiers."""

    raw_tokens = re.findall(r"[a-zA-Z0-9_]+", text)
    tokens: set[str] = set()
    for token in raw_tokens:
        camel_split = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", token)
        for part in camel_split.lower().split("_"):
            if len(part) >= 2:
                tokens.add(part)
        if "_" in token and len(token) >= 3:
            tokens.add(token.lower())
    return tokens


class RepositoryRetriever:
    """Select and deterministically rank repository files relevant to a task."""

    def __init__(
        self,
        max_results: int = 20,
        max_content_scan_bytes: int = 100_000,
        enable_content_matching: bool = True,
        enable_fallback: bool = True,
        fallback_limit: int = 3,
        sensitive_file_filter: SensitiveFileFilter | None = None,
    ) -> None:
        self.max_results = max_results
        self.max_content_scan_bytes = max_content_scan_bytes
        self.enable_content_matching = enable_content_matching
        self.enable_fallback = enable_fallback
        self.fallback_limit = fallback_limit
        self.sensitive_file_filter = (
            sensitive_file_filter if sensitive_file_filter is not None else SensitiveFileFilter()
        )

    def retrieve(
        self,
        task: str,
        index: RepositoryIndex,
    ) -> list[str]:
        """Return deterministically ranked file paths relevant to the task."""

        if not task or not task.strip():
            return []

        raw_keywords = _tokenize(task)
        direct_keywords = raw_keywords - STOPWORDS
        if not direct_keywords:
            direct_keywords = raw_keywords

        if not direct_keywords:
            return []

        related_keywords: set[str] = set()
        for keyword in direct_keywords:
            related_keywords.update(RELATED_VOCABULARY.get(keyword, ()))
        related_keywords -= direct_keywords

        can_scan_content = self.enable_content_matching and index.root.is_dir()
        resolved_root = index.root.resolve() if can_scan_content else None

        scored: list[tuple[float, str]] = []

        for file in index.files:
            path_posix = file.path.as_posix()
            score = self._score_file(
                file_path=file.path,
                extension=file.extension,
                size_bytes=file.size_bytes,
                direct_keywords=direct_keywords,
                related_keywords=related_keywords,
                resolved_root=resolved_root,
            )

            if score > 0:
                scored.append((score, path_posix))

        if not scored and self.enable_fallback:
            return self._fallback_files(index)

        scored.sort(key=lambda item: (-item[0], item[1]))
        return [path for _, path in scored[: self.max_results]]

    def _score_file(
        self,
        *,
        file_path: Path,
        extension: str,
        size_bytes: int,
        direct_keywords: set[str],
        related_keywords: set[str],
        resolved_root: Path | None,
    ) -> float:
        path_posix = file_path.as_posix().lower()
        stem_tokens = _tokenize(file_path.stem)
        stem_lower = file_path.stem.lower()
        dir_tokens: set[str] = set()
        for part in file_path.parts[:-1]:
            dir_tokens.update(_tokenize(part))

        score = 0.0

        for keyword in direct_keywords:
            if keyword in stem_tokens:
                score += 10.0
            elif any(
                len(token) >= 4 and (keyword.startswith(token) or token.startswith(keyword))
                for token in stem_tokens
            ):
                score += 7.0
            elif keyword in stem_lower:
                score += 6.0

            if keyword in dir_tokens:
                score += 5.0
            elif keyword in path_posix:
                score += 3.0

        matched_related_stem = False
        matched_related_dir = False
        for related in related_keywords:
            if not matched_related_stem and (related in stem_tokens or related in stem_lower):
                score += 3.0
                matched_related_stem = True
            elif not matched_related_dir and related in dir_tokens:
                score += 2.0
                matched_related_dir = True

        if (
            resolved_root is not None
            and extension.lower() in TEXT_CONTENT_EXTENSIONS
            and size_bytes <= self.max_content_scan_bytes
            and not self.sensitive_file_filter.is_sensitive(file_path)
        ):
            content_score = self._score_file_content(
                resolved_root=resolved_root,
                relative_path=file_path,
                direct_keywords=direct_keywords,
                related_keywords=related_keywords,
            )
            score += content_score

        if score > 0:
            if extension.lower() in SOURCE_EXTENSIONS:
                score += 0.5
            if any(part.lower() in {"src", "app"} for part in file_path.parts[:-1]):
                score += 0.25

        return score

    def _score_file_content(
        self,
        *,
        resolved_root: Path,
        relative_path: Path,
        direct_keywords: set[str],
        related_keywords: set[str],
    ) -> float:
        candidate = resolved_root / relative_path
        if candidate.is_symlink():
            return 0.0

        try:
            resolved = candidate.resolve(strict=True)
            if not resolved.is_relative_to(resolved_root) or not resolved.is_file():
                return 0.0
            raw_bytes = resolved.read_bytes()
        except OSError:
            return 0.0

        if b"\x00" in raw_bytes:
            return 0.0

        text = raw_bytes.decode("utf-8", errors="ignore").lower()
        content_tokens = _tokenize(text)

        score = 0.0
        for keyword in direct_keywords:
            if keyword in content_tokens or keyword in text:
                score += 4.0

        for related in related_keywords:
            if related in content_tokens:
                score += 1.0

        return score

    def _fallback_files(self, index: RepositoryIndex) -> list[str]:
        candidates: list[str] = []
        for file in index.files:
            if self.sensitive_file_filter.is_sensitive(file.path):
                continue
            if file.path.name.lower() in ENTRYPOINT_FILENAMES:
                candidates.append(file.path.as_posix())

        candidates.sort()
        return candidates[: self.fallback_limit]
