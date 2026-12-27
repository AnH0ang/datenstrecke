from typing import Any

from datenstrecke.engine.learning.trees.base import BaseTreeReader, Node


def nodes_of(fitted: Any, classes: list[str]) -> list[Node]:
    """The nodes of one decision tree of scikit-learn."""
    tree = fitted.tree_
    found = []
    for place in range(tree.node_count):
        weights, label = tree.value[place][0], ""
        value = float(weights[0])
        if classes:
            # Older versions keep counts here and newer ones shares.
            shares = weights / (weights.sum() or 1)
            best = 1 if len(classes) == 2 else int(shares.argmax())
            value, label = float(shares[best]), "" if len(classes) == 2 else classes[best]
        leaf = tree.children_left[place] == tree.children_right[place]
        found.append(
            Node(
                value=value,
                label=label,
                rows=int(tree.n_node_samples[place]),
                column=None if leaf else int(tree.feature[place]),
                at=float(tree.threshold[place]),
                left=int(tree.children_left[place]),
                right=int(tree.children_right[place]),
            )
        )
    return found


class Classifiers(BaseTreeReader):
    """A decision tree or a forest that tells classes apart. Its values are shares of the rows."""

    unit = "share"

    def matches(self, estimator: Any) -> bool:
        from sklearn.ensemble import ExtraTreesClassifier, RandomForestClassifier
        from sklearn.tree import DecisionTreeClassifier

        return isinstance(estimator, DecisionTreeClassifier | RandomForestClassifier | ExtraTreesClassifier)

    def count(self, estimator: Any) -> int:
        return len(getattr(estimator, "estimators_", [estimator]))

    def nodes(self, estimator: Any, number: int) -> list[Node]:
        trees = getattr(estimator, "estimators_", [estimator])
        return nodes_of(trees[number], [str(name) for name in estimator.classes_])


class Regressors(BaseTreeReader):
    """A decision tree or a forest that predicts a number."""

    unit = "value"

    def matches(self, estimator: Any) -> bool:
        from sklearn.ensemble import ExtraTreesRegressor, RandomForestRegressor
        from sklearn.tree import DecisionTreeRegressor

        return isinstance(estimator, DecisionTreeRegressor | RandomForestRegressor | ExtraTreesRegressor)

    def count(self, estimator: Any) -> int:
        return len(getattr(estimator, "estimators_", [estimator]))

    def nodes(self, estimator: Any, number: int) -> list[Node]:
        return nodes_of(getattr(estimator, "estimators_", [estimator])[number], [])


class Boosted(BaseTreeReader):
    """Gradient boosting. With several classes, each round has one tree per class."""

    def matches(self, estimator: Any) -> bool:
        from sklearn.ensemble import GradientBoostingClassifier, GradientBoostingRegressor

        return isinstance(estimator, GradientBoostingClassifier | GradientBoostingRegressor)

    def count(self, estimator: Any) -> int:
        return estimator.estimators_.size

    def nodes(self, estimator: Any, number: int) -> list[Node]:
        return nodes_of(estimator.estimators_.reshape(-1)[number], [])
