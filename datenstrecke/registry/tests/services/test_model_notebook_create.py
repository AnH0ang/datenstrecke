from datenstrecke.projects import repositories
from datenstrecke.projects.tests.utils import folder_of
from datenstrecke.registry.services.notebooks import model_notebook_create
from datenstrecke.registry.tests.factories import ModelFactory


def test_the_training_code_of_a_version_is_a_file_of_the_branch(shop, owner):
    member = {"name": "knn", "estimator": "sklearn.neighbors.KNeighborsClassifier", "params": {"n_neighbors": 7}}
    model = {
        "uri": "models:/m/1", "version": "1", "run_id": "r", "task": "classification", "target": "ok",
        "features": ["x", "plan"], "schema_": {"x": "Float64", "plan": "String"}, "trained_on": "totals@f00",
        "recipe": {"target": "ok", "features": ["x", "plan"], "members": [member]},
    }  # fmt: skip
    snapshot = ModelFactory(project=shop, manifest={"metrics": {}, "model": model, "report": None})
    path = model_notebook_create(
        project=shop, branch="work", node=snapshot.node, fingerprint=snapshot.fingerprint, name="again", actor=owner
    )
    assert path == "notebooks/again.py"
    text, _ = repositories.file_read(folder_of("shop"), "work", path)
    assert 'ds.dataset("totals")' in text.replace("'", '"')
    assert "n_neighbors=7" in text
    compile(text, path, "exec")
