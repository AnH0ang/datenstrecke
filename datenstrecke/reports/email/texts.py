import re
from collections.abc import Iterable, Iterator

from markdown_it import MarkdownIt
from markdown_it.token import Token

READER = MarkdownIt("commonmark").enable(["table", "strikethrough"])
OUTSIDE = re.compile(r"(https?:|mailto:)", re.IGNORECASE)


def markdown_html(text: str) -> str:
    """Markdown as HTML, without what the Studio does not show either: HTML in it, and pictures."""
    tokens = [token for token in READER.parse(text) if token.type != "html_block"]
    for token in tokens:
        if token.type == "heading_open":
            # As large as the titles of the charts, which a mail program knows nothing of.
            token.attrSet("style", "margin: 28px 0 6px; font-size: 17px; line-height: 1.3;")
        if token.children:
            token.children = [*shown(token.children)]
    return READER.renderer.render(tokens, READER.options, {})


def shown(tokens: Iterable[Token]) -> Iterator[Token]:
    """A link to something in the project leads nowhere from an email, so only its text is left."""
    kept = True
    for token in tokens:
        match token.type:
            case "html_inline":
                continue
            case "image":
                yield Token("text", "", 0, content=token.content)
                continue
            case "link_open":
                kept = bool(OUTSIDE.match(str(token.attrs.get("href", ""))))
        if kept or token.type not in ("link_open", "link_close"):
            yield token
