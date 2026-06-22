import logging
from urllib.parse import urlencode

logger = logging.getLogger(__name__)


def normalize_redirect_uri(redirect_uri: str) -> str:
    value = redirect_uri.strip()
    if "://" not in value:
        raise ValueError("redirect_uri must include a scheme")

    scheme, rest = value.split("://", 1)
    return f"{scheme.lower()}://{rest.rstrip('/')}"


def validate_redirect_uri(redirect_uri: str) -> str:
    value = normalize_redirect_uri(redirect_uri)
    logger.debug("Accepted redirect_uri=%r (normalized=%r)", redirect_uri, value)
    return value


def build_app_redirect(redirect_uri: str, **params: str | None) -> str:
    query = urlencode({key: value for key, value in params.items() if value is not None})
    separator = "&" if "?" in redirect_uri else "?"
    return f"{redirect_uri}{separator}{query}"
