from pathlib import Path


class SensitiveFileFilter:
    """Identify files that should not be read by the agent."""

    SENSITIVE_NAMES = {
        ".env",
        ".env.local",
        ".env.production",
        "id_rsa",
        "id_ed25519",
        "credentials.json",
        ".npmrc",
        ".pypirc",
    }

    SENSITIVE_SUFFIXES = {
        ".pem",
        ".key",
        ".p12",
        ".pfx",
    }

    def is_sensitive(self, path: Path) -> bool:
        """Return whether a file path is considered sensitive."""

        if path.name.lower() in self.SENSITIVE_NAMES:
            return True

        return path.suffix.lower() in self.SENSITIVE_SUFFIXES
