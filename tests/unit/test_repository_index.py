from pathlib import Path

import pytest
from pydantic import ValidationError

from codeagent.application.repository_discovery.models import (
    FileMetadata,
    RepositoryIndex,
)


def test_file_metadata_stores_file_information() -> None:
    metadata = FileMetadata(
        path=Path("src/main.py"),
        extension=".py",
        size_bytes=1200,
    )

    assert metadata.path == Path("src/main.py")
    assert metadata.extension == ".py"
    assert metadata.size_bytes == 1200


def test_file_metadata_rejects_negative_size() -> None:
    with pytest.raises(ValidationError):
        FileMetadata(
            path=Path("src/main.py"),
            extension=".py",
            size_bytes=-1,
        )


def test_repository_index_stores_files() -> None:
    file_metadata = FileMetadata(
        path=Path("src/main.py"),
        extension=".py",
        size_bytes=1200,
    )

    index = RepositoryIndex(
        root=Path("/project"),
        files=(file_metadata,),
    )

    assert index.root == Path("/project")
    assert len(index.files) == 1
    assert index.files[0].path == Path("src/main.py")


def test_repository_index_can_be_empty() -> None:
    index = RepositoryIndex(root=Path("/project"))

    assert index.files == ()
