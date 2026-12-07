"""Browser-safe sourced HTTPS links shared by presentation services."""

from urllib.parse import urlsplit


def safe_https_reference(reference: str) -> str | None:
    """Return a browser-safe HTTPS reference or no executable link."""
    try:
        parsed = urlsplit(reference)
        if (
            parsed.scheme == "https"
            and parsed.hostname
            and not parsed.username
            and not parsed.password
            and not any(character.isspace() for character in reference)
            and "\\" not in reference
        ):
            _ = parsed.port
            return reference
    except ValueError:
        pass
    return None
