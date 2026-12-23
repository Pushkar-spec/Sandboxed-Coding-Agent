from pathlib import Path


class SensitiveFileFilter:
    """Identify files that should not be read by the agent."""

    SENSITIVE_NAMES = {
        ".env",
        ".env.local",
        ".env.production",
        ".env.development",
        ".env.test",
        ".env.staging",
        "id_rsa",
        "id_ed25519",
        "id_dsa",
        "id_ecdsa",
        "credentials.json",
        "secrets.json",
        ".npmrc",
        ".pypirc",
        ".netrc",
        ".htpasswd",
    }

    ALLOWED_ENV_TEMPLATES = {
        ".env.example",
        ".env.sample",
        ".env.template",
    }

    SENSITIVE_SUFFIXES = {
        ".pem",
        ".key",
        ".p12",
        ".pfx",
        ".jks",
        ".keystore",
    }

    SENSITIVE_DIRECTORIES = {
        ".ssh",
        ".gnupg",
        ".aws",
    }

    def is_sensitive(self, path: Path) -> bool:
        """Return whether a file path is considered sensitive."""

        name = path.name.lower()

        if any(part.lower() in self.SENSITIVE_DIRECTORIES for part in path.parts):
            return True

        if name in self.SENSITIVE_NAMES:
            return True

        if name.startswith(".env.") and name not in self.ALLOWED_ENV_TEMPLATES:
            return True

        return path.suffix.lower() in self.SENSITIVE_SUFFIXES
