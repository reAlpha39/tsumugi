import logging
import traceback

from fastapi import HTTPException

from app.assistant.tools.base import ToolError

logger = logging.getLogger(__name__)


def scrub(value, secrets):
    """The value with every secret replaced by ***, through strings, dicts and lists."""
    if isinstance(value, str):
        for secret in secrets:
            if secret:
                value = value.replace(secret, '***')
        return value
    if isinstance(value, dict):
        return {scrub(k, secrets): scrub(v, secrets) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [scrub(v, secrets) for v in value]
    return value


def scrubbed_traceback(exc, secrets) -> str:
    # Formatted and scrubbed by hand: exc_info would log the exception's own text, which may hold a token or key.
    return scrub(''.join(traceback.format_exception(exc)), secrets)


def tool_error_text(exc, secrets):
    """What the model is told when a tool fails. A route's own error text is passed on; any other exception is logged
    here and reported by type only, so nothing it carries (a path, a token) reaches the chat."""
    if isinstance(exc, HTTPException):
        message = str(exc.detail)
    elif isinstance(exc, ToolError):
        message = str(exc)
    else:
        logger.error('assistant tool failed: %s', scrubbed_traceback(exc, secrets))
        message = f'Tool failed: {type(exc).__name__}'
    return scrub(message, secrets)
