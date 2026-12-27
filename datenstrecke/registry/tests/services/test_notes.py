import pytest
from django.core.exceptions import ValidationError

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.registry.models import ModelCard, ModelNote
from datenstrecke.registry.services.cards import model_card_set
from datenstrecke.registry.services.notes import model_note_set
from datenstrecke.registry.tests.factories import ModelFactory
from datenstrecke.runs.tests.factories import SnapshotFactory
from datenstrecke.users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db


def test_a_note_is_written_and_replaced():
    snapshot, first, second = ModelFactory(), UserFactory(), UserFactory()
    note = model_note_set(snapshot=snapshot, text=" Good ", tags=["Spring", "spring ", "", "eu"], actor=first)
    assert (note.text, note.tags, note.edited_by) == ("Good", ["spring", "eu"], first)
    again = model_note_set(snapshot=snapshot, text="", tags=[], actor=second)
    assert (again.id, again.text, again.tags, again.edited_by) == (note.id, "", [], second)


def test_a_note_goes_with_its_version():
    snapshot = ModelFactory()
    model_note_set(snapshot=snapshot, text="Good", tags=[], actor=UserFactory())
    snapshot.delete()
    assert not ModelNote.objects.exists()


def test_a_card_is_for_a_trained_model():
    table, actor = SnapshotFactory(), UserFactory()
    values = {"purpose": "Whom to call", "limitations": "", "contact": "Ada", "actor": actor}
    with pytest.raises(ApplicationError, match="not a model"):
        model_card_set(project=table.project, node=table.node, **values)
    model = ModelFactory(project=table.project)
    card = model_card_set(project=table.project, node=model.node, **values)
    assert (card.purpose, card.contact, card.editor) == ("Whom to call", "Ada", actor.label)
    model_card_set(project=table.project, node=model.node, **{**values, "purpose": "Whom to write"})
    assert ModelCard.objects.get().purpose == "Whom to write"
    with pytest.raises(ValidationError):
        model_card_set(project=table.project, node=model.node, **{**values, "contact": "x" * 201})
