import re

from codeagent.application.repository_discovery.models import (
    RepositoryIndex,
)


class RepositoryRetriever:
    """Select repository files relevant to a task."""

    def retrieve(
        self,
        task: str,
        index: RepositoryIndex,
    ) -> list[str]:
        """Return file paths that match task keywords."""

        keywords = {
            word.lower() for word in re.findall(r"\b[a-zA-Z0-9_]+\b", task) if len(word) > 2
        }

        relevant_files: list[str] = []

        for file in index.files:
            path_text = file.path.as_posix().lower()

            if any(keyword in path_text for keyword in keywords):
                relevant_files.append(str(file.path.as_posix()))

        return relevant_files
