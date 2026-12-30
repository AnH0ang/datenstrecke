import re

from django.utils.translation import gettext as _
from pydantic_ai.exceptions import ModelAPIError, ModelHTTPError


def problem_of(error: Exception) -> str:
    """What a person needs to know about an error, without the answer of the server around it."""
    match error:
        case ModelHTTPError(status_code=status, body=body):
            said = message_in(body) or str(body or "")
            hint = {
                401: _("The key is wrong"),
                403: _("The key may not do this"),
                404: _("No such model or address"),
            }
            answered = _("The language model answered {status}").format(status=status)
            return ". ".join(filter(None, [answered, hint.get(status), said]))
        case ModelAPIError():
            return _("The language model gave no answer: {error}").format(error=error)
        case other:
            return re.sub(r"\s+", " ", str(other))


def message_in(body: object) -> str:
    """The message in `{"error": {"message": …}}`, as OpenAI, Anthropic and most others write it."""
    while isinstance(body, dict):
        body = body.get("message") or body.get("error")
    return body if isinstance(body, str) else ""
