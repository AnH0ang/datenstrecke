import pytest

from datenstrecke.engine.documents import DocumentError, document_format, document_load, plain


def test_only_true_and_false_are_booleans() -> None:
    assert plain(document_load("on: yes\nno: NO\nreal: true\n")) == {"on": "yes", "no": "NO", "real": True}


@pytest.mark.parametrize(
    ("text", "message", "line"),
    [
        ("a: &x 1\nb: *x\n", "Anchors", 1),
        ("a: 1\n---\nb: 2\n", "one document", 2),
        ("a: 1\na: 2\n", "duplicate", 2),
        ("a: [1\n", "expected", 2),
        ("- 1\n", "mapping", 1),
    ],
)
def test_bad_documents_name_their_line(text: str, message: str, line: int) -> None:
    with pytest.raises(DocumentError, match=message) as caught:
        document_load(text)
    assert caught.value.line == line


def test_merge_keys_are_refused() -> None:
    with pytest.raises(DocumentError, match="Merge keys"):
        document_load("a:\n  <<: {x: 1}\n")


MESSY = """\
description: One   # why
nodes:
    # reads orders
    orders:
        connection: files
        type: source
        path: orders.parquet
    big: {type: query, input: orders, ops: [{filter: amount > 10}]}


    # the end
    last:
        type: query
        input: big   # keep this
        ops:
        - limit: 5
"""


def test_format_is_canonical_and_keeps_comments() -> None:
    formatted = document_format(MESSY)
    assert document_format(formatted) == formatted
    assert plain(document_load(formatted)) == plain(document_load(MESSY))
    for comment in ("# why", "# reads orders", "# the end", "# keep this"):
        assert comment in formatted
    assert formatted.index("type: source") < formatted.index("connection: files")
    assert "\n\n  # the end\n  last:\n" in formatted


def test_format_leaves_block_text_alone() -> None:
    text = "nodes:\n  a:\n    type: sql\n    query: |\n      SELECT 1\n\n\n      # not a comment\n      FROM x\n"
    assert plain(document_load(document_format(text))) == plain(document_load(text))
