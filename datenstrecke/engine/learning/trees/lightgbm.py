from typing import Any

from datenstrecke.engine.learning.trees.base import BaseTreeReader, Node


class LightGBM(BaseTreeReader):
    """With several classes, each round has one tree per class."""

    def matches(self, estimator: Any) -> bool:
        return type(estimator).__module__.startswith("lightgbm.")

    def count(self, estimator: Any) -> int:
        return estimator.booster_.num_trees()

    def nodes(self, estimator: Any, number: int) -> list[Node]:
        booster = estimator.booster_
        turn, place = divmod(number, booster.num_model_per_iteration())
        root = booster.dump_model(start_iteration=turn, num_iteration=1)["tree_info"][place]["tree_structure"]
        waiting, found = [root], []
        while waiting:
            node = waiting.pop(0)
            if "split_feature" not in node:
                found.append(Node(value=node["leaf_value"], rows=node.get("leaf_count")))
                continue
            # The two below come after everything that is known or waits already.
            left = len(found) + len(waiting) + 1
            waiting += [node["left_child"], node["right_child"]]
            native = node["decision_type"] == "=="
            # It writes 0 as 1e-35.
            at = 0 if native or abs(node["threshold"]) < 1e-30 else float(node["threshold"])
            found.append(
                Node(
                    value=node["internal_value"],
                    rows=node["internal_count"],
                    column=node["split_feature"],
                    at=at,
                    among=tuple(map(int, str(node["threshold"]).split("||"))) if native else (),
                    left=left,
                    right=left + 1,
                )
            )
        return found
