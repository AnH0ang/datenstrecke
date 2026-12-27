import pytest

from datenstrecke.core.exceptions import NotFoundError
from datenstrecke.projects.tests.factories import ProjectFactory
from datenstrecke.registry.selectors.cards import model_card_get, model_card_text
from datenstrecke.registry.tests.factories import (
    EvaluationFactory,
    ModelCardFactory,
    ModelFactory,
    ModelNoteFactory,
)

pytestmark = pytest.mark.django_db


def test_a_model_without_a_card_has_an_empty_one():
    project = ProjectFactory()
    assert model_card_get(project=project, node="churn_model").purpose == ""
    card = ModelCardFactory(project=project)
    assert model_card_get(project=project, node="churn_model") == card


def test_the_card_says_what_is_known_and_what_was_written():
    model = ModelFactory()
    EvaluationFactory(model=model)
    ModelNoteFactory(snapshot=model)
    ModelCardFactory(project=model.project)
    text = model_card_text(project=model.project, node=model.node, fingerprint=model.fingerprint)
    assert text.startswith("# churn_model, version 3\n\n## Purpose\n\nWhom to call\n")
    for line in (
        "| Predicts | churned, a classification |",
        "| Tags | spring |",
        "| Metric | Validation | evaluation |",
        "| roc_auc |  | 0.8 |",
        "| age | 0.21 |",
        # A value must not break the table.
        r"| a\|b | 30 | 0.7 | 0.5 |",
        "| Gets the outcome as often | 0.75 |",
        "- Only 80 rows",
        "Trained after the price change",
    ):
        assert line in text.splitlines(), line
    assert "## Checks" not in text


def test_a_version_that_is_gone_has_no_card():
    with pytest.raises(NotFoundError):
        model_card_text(project=ProjectFactory(), node="churn_model", fingerprint="f0")
