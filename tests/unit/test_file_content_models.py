from pathlib import Path

import pytest
from pydantic import ValidationError

from codeagent.application.repository_discovery.models import (
    FileContent,
    FileReadFailure,
)


def test_file_content_stores_file_information() -> None:
    file_content = FileContent(
        path=Path("src/auth.py"),
        content="def login(): pass",
        size_bytes=17,
    )

    assert file_content.path == Path("src/auth.py")
    assert file_content.content == "def login(): pass"
    assert file_content.size_bytes == 17


def test_file_content_rejects_negative_size() -> None:
    with pytest.raises(ValidationError):
        FileContent(
            path=Path("src/auth.py"),
            content="def login(): pass",
            size_bytes=-1,
        )


def test_file_read_failure_stores_failure_information() -> None:
    failure = FileReadFailure(
        path=Path(".env"),
        reason="Sensitive file excluded",
    )

    assert failure.path == Path(".env")
    assert failure.reason == "Sensitive file excluded"


def test_file_read_failure_rejects_missing_reason() -> None:
    with pytest.raises(ValidationError):
        FileReadFailure.model_validate({"path": Path(".env")})
