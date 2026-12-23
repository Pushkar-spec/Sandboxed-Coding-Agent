from pathlib import Path

import pytest

from codeagent.application.repository_discovery.sensitive_file_filter import (
    SensitiveFileFilter,
)


@pytest.fixture
def file_filter() -> SensitiveFileFilter:
    return SensitiveFileFilter()


@pytest.mark.parametrize(
    "filename",
    [
        ".env",
        ".env.local",
        ".env.production",
        ".env.staging",
        "config/.env.dev",
        "id_rsa",
        "id_ed25519",
        ".ssh/config",
        "credentials.json",
        "secrets.json",
        ".npmrc",
        ".pypirc",
        "private.pem",
        "server.key",
        "certificate.p12",
        "certificate.pfx",
    ],
)
def test_filter_identifies_sensitive_files(
    file_filter: SensitiveFileFilter,
    filename: str,
) -> None:
    assert file_filter.is_sensitive(Path(filename)) is True


@pytest.mark.parametrize(
    "filename",
    [
        "main.py",
        "README.md",
        "requirements.txt",
        "config.yaml",
        "app.ts",
        ".env.example",
    ],
)
def test_filter_allows_normal_files(
    file_filter: SensitiveFileFilter,
    filename: str,
) -> None:
    assert file_filter.is_sensitive(Path(filename)) is False


def test_filter_is_case_insensitive(
    file_filter: SensitiveFileFilter,
) -> None:
    assert file_filter.is_sensitive(Path(".ENV")) is True
    assert file_filter.is_sensitive(Path("PRIVATE.PEM")) is True
