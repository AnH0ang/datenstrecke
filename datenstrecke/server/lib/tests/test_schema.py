import msgspec
import pytest

from datenstrecke.server.lib.schema import Email, Input, Output, Slug, Text


class Letter(Input):
    verbatim = frozenset({"body"})

    subject: Text
    body: str = ""


def test_spaces_around_a_text_are_cut_off_unless_they_mean_something():
    letter = msgspec.json.decode(b'{"subject": " Hello ", "body": " x "}', type=Letter)
    assert (letter.subject, letter.body) == ("Hello", " x ")
    with pytest.raises(msgspec.ValidationError):
        msgspec.json.decode(b'{"subject": "  "}', type=Letter)


@pytest.mark.parametrize(("kind", "bad"), [(Email, "pat"), (Email, "pat@example"), (Slug, "a b"), (Slug, "a/b")])
def test_bad_values_are_refused(kind, bad):
    with pytest.raises(msgspec.ValidationError):
        msgspec.convert(bad, kind)


def test_an_answer_reads_properties_and_takes_other_values():
    class Card(Output, kw_only=True):
        secret_names: list[str] = msgspec.field(name="secrets")
        editor: str

    class Row:
        secret_names = ["key"]

        @property
        def editor(self):
            raise RuntimeError("Not loaded")

    assert msgspec.json.encode(Card.of(Row(), editor="Olga")) == b'{"secrets":["key"],"editor":"Olga"}'
