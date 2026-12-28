import re

from pydantic_ai.exceptions import ModelAPIError, ModelHTTPError


def problem_of(error: Exception) -> str:
    """What a person needs to know about an error, without the answer of the server around it."""
    match error:
        case ModelHTTPError(status_code=status, body=body):
            said = message_in(body) or str(body or "")
            hint = {401: "The key is wrong", 403: "The key may not do this", 404: "No such model or address"}
            return ". ".join(filter(None, [f"The language model answered {status}", hint.get(status), said]))
        case ModelAPIError():
            return f"The language model gave no answer: {error}"
        case _:
            return re.sub(r"\s+", " ", str(error))


def message_in(body: object) -> str:
    """The message in `{"error": {"message": …}}`, as OpenAI, Anthropic and most others write it."""
    while isinstance(body, dict):
        body = body.get("message") or body.get("error")
    return body if isinstance(body, str) else ""
