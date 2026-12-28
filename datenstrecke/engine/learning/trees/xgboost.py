import json
from typing import Any

from datenstrecke.engine.learning.trees.base import BaseTreeReader, Node


class XGBoost(BaseTreeReader):
    """XGBoost keeps no count of the rows, and only leaves have a value."""

    def matches(self, estimator: Any) -> bool:
        return type(estimator).__module__.startswith("xgboost.")

    def count(self, estimator: Any) -> int:
        return len(estimator.get_booster().get_dump())

    def nodes(self, estimator: Any, number: int) -> list[Node]:
        booster = estimator.get_booster()
        names = booster.feature_names or [f"f{index}" for index in range(booster.num_features())]
        waiting, found = [json.loads(booster.get_dump(dump_format="json")[number])], []
        while waiting:
            node = waiting.pop(0)
            if "leaf" in node:
                found.append(Node(value=node["leaf"]))
                continue
            left = len(found) + len(waiting) + 1
            below = {child["nodeid"]: child for child in node["children"]}
            waiting += [below[node["yes"]], below[node["no"]]]
            at, column = node["split_condition"], names.index(node["split"])
            way: dict[str, Any] = {"among": tuple(at)} if isinstance(at, list) else {"at": float(at)}
            found.append(Node(value=None, column=column, **way, strict=True, left=left, right=left + 1))
        return found
