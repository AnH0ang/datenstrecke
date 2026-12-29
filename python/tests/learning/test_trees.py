"""Trees of every library, as the Studio draws them."""

import polars as pl
import pytest

from datenstrecke.errors import StepError
from datenstrecke.learning.recipe import Member
from datenstrecke.learning.trees import tree_read, trees_count
from datenstrecke.learning.trees.tree import Tree
from tests.learning.samples import CUSTOMERS, FEATURES, FOREST, LOGISTIC, TREE, combined, fitted


def deepest(tree: Tree) -> int:
    def depth(place: int) -> int:
        parent = tree.nodes[place].parent
        return 0 if parent is None else 1 + depth(parent)

    return max(map(depth, range(len(tree.nodes))))


@pytest.mark.parametrize(
    ("estimator", "params", "target", "total", "unit"),
    [
        ("tree.DecisionTreeRegressor", {"max_depth": 2}, "value", 1, "value"),
        ("ensemble.ExtraTreesClassifier", {"n_estimators": 3, "max_depth": 2}, "level", 3, "share"),
        ("ensemble.RandomForestRegressor", {"n_estimators": 4, "max_depth": 2}, "value", 4, "value"),
        ("ensemble.GradientBoostingRegressor", {"n_estimators": 5, "max_depth": 2}, "value", 5, "score"),
        ("ensemble.HistGradientBoostingClassifier", {"max_iter": 3, "max_leaf_nodes": 4}, "level", 9, "score"),
    ],
)
def test_the_trees_of_scikit_learn(estimator: str, params: dict, target: str, total: int, unit: str) -> None:
    model = fitted(f"sklearn.{estimator}", target, **params)
    tree = tree_read(model, total - 1)
    assert (trees_count(model), tree.total, tree.unit) == (total, total, unit)
    root, first, *_ = tree.nodes
    assert (root.parent, root.rule, first.parent) == (None, "", 0)
    assert sum(node.rows or 0 for node in tree.nodes if node.parent == 0) == root.rows


def test_the_trees_of_lightgbm() -> None:
    pytest.importorskip("lightgbm")
    model = fitted("lightgbm.LGBMClassifier", "level", n_estimators=4, num_leaves=5, verbosity=-1, n_jobs=1)
    tree = tree_read(model, 5, depth=2)
    assert (tree.total, tree.nodes[0].rows, deepest(tree)) == (12, 400, 2)
    assert any(not node.leaf for node in tree.nodes[1:])


def test_the_trees_of_xgboost() -> None:
    pytest.importorskip("xgboost")
    # A blend of one gives its classes their names back, and the trees are inside of it.
    model = fitted("xgboost.XGBClassifier", "leaves", n_estimators=4, max_depth=2, n_jobs=1)
    tree = tree_read(model, 3)
    assert (tree.total, tree.number, tree.unit) == (4, 3, "score")
    assert (tree.nodes[0].rows, tree.nodes[0].rule) == (None, "")
    assert all(node.value is not None for node in tree.nodes if node.leaf)
    assert {node.rule.split(" ")[0] for node in tree.nodes[1:]} <= set(FEATURES)


@pytest.mark.parametrize("ensemble", ["blend", "stack"])
def test_the_trees_of_an_ensemble_are_counted_from_one_member_to_the_next(ensemble: str) -> None:
    members = [
        Member(name="linear", estimator=LOGISTIC),
        Member(name="small", estimator=TREE, params={"max_depth": 1}),
        Member(name="forest", estimator=FOREST, params={"n_estimators": 3, "max_depth": 2}),
    ]
    model = combined(members, "leaves", ensemble=ensemble)
    first, last = tree_read(model, 0), tree_read(model, 3)
    assert trees_count(model) == 4
    assert (len(first.nodes), first.number) == (3, 0)
    assert (len(last.nodes) > 3, last.number) == (True, 3)
    with pytest.raises(StepError, match="no tree 5"):
        tree_read(model, 4)


def test_rules_speak_of_the_columns_of_the_table() -> None:
    rows = CUSTOMERS.with_columns(vip=pl.col("age") > 70)
    model = fitted(TREE, "vip", ["plan"], rows)
    assert {node.rule for node in tree_read(model).nodes[1:3]} <= {
        f"plan is {no}{name}" for name in ("free", "basic", "pro") for no in ("", "not ")
    }
    twin = fitted(TREE, "leaves", ["vip"], rows)
    assert [node.rule for node in tree_read(twin).nodes[1:]] == ["vip is false", "vip is true"]
    assert trees_count(fitted(LOGISTIC, "leaves")) == 0
