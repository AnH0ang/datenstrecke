from typing import Any

from datenstrecke.engine.learning.trees.base import BaseTreeReader, Node


class Histogram(BaseTreeReader):
    """The histogram-based boosting of scikit-learn. It has no public way to its trees."""

    def matches(self, estimator: Any) -> bool:
        from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor

        kinds = HistGradientBoostingClassifier | HistGradientBoostingRegressor
        return isinstance(estimator, kinds) and hasattr(estimator, "_predictors")

    def count(self, estimator: Any) -> int:
        return sum(len(trees) for trees in estimator._predictors)  # noqa: SLF001

    def nodes(self, estimator: Any, number: int) -> list[Node]:
        trees = [tree for trees in estimator._predictors for tree in trees]  # noqa: SLF001
        return [
            Node(
                value=float(node["value"]),
                rows=int(node["count"]),
                column=None if node["is_leaf"] else int(node["feature_idx"]),
                at=float(node["num_threshold"]),
                left=int(node["left"]),
                right=int(node["right"]),
            )
            for node in trees[number].nodes
        ]
