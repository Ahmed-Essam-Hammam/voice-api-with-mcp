import hmac

from .config import Settings


def is_valid_token(supplied: str | None, settings: Settings) -> bool:
    if not isinstance(supplied, str) or not supplied:
        return False
    candidate = supplied.encode()
    valid = False
    for token in settings.token_list:
        valid |= hmac.compare_digest(candidate, token.encode())
    return valid

