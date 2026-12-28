from datetime import timedelta

import pytest
from django.utils import timezone

from datenstrecke.core.exceptions import NotFoundError
from datenstrecke.projects.tests.factories import ProjectFactory
from datenstrecke.registry.documents.markdown import markdown_write
from datenstrecke.registry.documents.page import page_write
from datenstrecke.registry.selectors.cards import model_card_document, model_card_get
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
    # The older build of the same evaluation says nothing new.
    EvaluationFactory(model=model, built_at=timezone.now() - timedelta(days=1))
    EvaluationFactory(model=model)
    ModelNoteFactory(snapshot=model)
    ModelCardFactory(project=model.project)
    text = markdown_write(model_card_document(project=model.project, node=model.node, fingerprint=model.fingerprint))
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


def test_the_card_as_a_page_draws_the_curves_and_escapes_what_people_wrote():
    model = ModelFactory()
    evaluation = EvaluationFactory(model=model)
    evaluation.manifest["report"] |= {"outcomes": ["True"], "curves": {"roc": [[0, 0], [0.5, 0.8], [1, 1]]}}
    evaluation.save()
    ModelCardFactory(project=model.project, purpose="Whom to <script>call</script>")
    page = page_write(model_card_document(project=model.project, node=model.node, fingerprint=model.fingerprint))
    assert "<title>churn_model, version 3</title>" in page
    assert "Whom to &lt;script&gt;call" in page
    assert "<script" not in page
    assert "Curves of True" in page
    assert 'd="M0.0 200.0L150.0 40.0L300.0 0.0"' in page
    # The importance is drawn, and the groups are a table.
    assert '<i style="width: 100.0%"></i></span><span class="number">0.21</span>' in page
    assert '<td>a|b</td><td class="number">30</td>' in page
    assert "Checks" not in page


def test_a_version_that_is_gone_has_no_card():
    with pytest.raises(NotFoundError):
        model_card_document(project=ProjectFactory(), node="churn_model", fingerprint="f0")
