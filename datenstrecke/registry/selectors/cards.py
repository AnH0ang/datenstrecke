"""The card of a model: what people wrote about it, and what is known about it anyway, on one page."""

from typing import Any

from datenstrecke.core.exceptions import NotFoundError
from datenstrecke.engine.learning.metrics import metrics_sort
from datenstrecke.engine.learning.unlabeled.clustering import Clustering
from datenstrecke.engine.learning.unlabeled.traits import traits_tell
from datenstrecke.projects.models import Project
from datenstrecke.registry.models import ModelCard
from datenstrecke.registry.selectors.versions import Evaluation, Version, evaluation_get, model_version_list

FINDS = {
    "clustering": "clusters, which are groups of similar rows",
    "anomalies": "anomalies, which are rows that are unlike the others",
}
"""What a model does that learned without a target."""
FAIRNESS = {
    "demographic_parity": "Gets the outcome as often",
    "equal_opportunity": "Gets the outcome as often when it should",
    "equalized_odds": "Is right and wrong as often",
    "predictive_parity": "Is right as often when it says so",
}


def model_card_get(*, project: Project, node: str) -> ModelCard:
    """An empty card for a model that nobody has described yet."""
    found = ModelCard.objects.select_related("edited_by").filter(project=project, node=node).first()
    return found or ModelCard(project=project, node=node)


def model_card_text(*, project: Project, node: str, fingerprint: str) -> str:
    """The card of one version as Markdown, to be kept beside a decision or handed to somebody outside."""
    versions = model_version_list(project=project, node=node)
    version = next((item for item in versions if item.snapshot.fingerprint == fingerprint), None)
    if version is None:
        raise NotFoundError
    card = model_card_get(project=project, node=node)
    lines = [f"# {node}, version {version.snapshot.manifest['model']['version']}", ""]
    lines += section("Purpose", [card.purpose or "Nobody has written it down yet."])
    lines += section("Limitations", [card.limitations or "Nobody has written them down yet."])
    lines += section("Facts", table(["What", "Value"], facts(project, version, card)))
    lines += section("Parameters", table(["Name", "Value"], list(version.snapshot.manifest["model"]["params"].items())))
    lines += section("Metrics", metrics(version))
    lines += section("Clusters", clusters(version))
    for evaluation in version.evaluations[:1]:
        lines += evaluation_sections(project, evaluation)
    lines += section("Warnings", [f"- {warning['message']}" for warning in version.warnings])
    lines += section(
        "Checks", [f"- {check.label}: {check.status}. {check.detail}".rstrip() for check in version.checks]
    )
    lines += section("Notes", [version.text] if version.text else [])
    return "\n".join(lines).rstrip() + "\n"


def section(title: str, body: list[str]) -> list[str]:
    """Nothing at all when there is nothing to say."""
    return [f"## {title}", "", *body, ""] if body else []


def table(head: list[str], rows: list[Any]) -> list[str]:
    def line(cells: Any) -> str:
        shown = (f"{cell:.4g}" if isinstance(cell, float) else str(cell) for cell in cells)
        return f"| {' | '.join(cell.replace('|', r'\|').replace('\n', ' ') for cell in shown)} |"

    return [line(head), line(["---"] * len(head)), *map(line, rows)] if rows else []


def facts(project: Project, version: Version, card: ModelCard) -> list[tuple[str, str]]:
    snapshot, model = version.snapshot, version.snapshot.manifest["model"]
    found = {
        "Project": project.slug,
        "Predicts": f"{model['target']}, a {model['task']}" if model["target"] else "",
        "Finds": FINDS.get(model["task"], ""),
        "Classes": ", ".join(version.classes) if model["target"] else "",
        "Made of": ", ".join(version.estimators),
        "Features": ", ".join(model["features"]),
        "Trained on": model["trained_on"],
        "Trained at": f"{snapshot.built_at:%Y-%m-%d %H:%M} UTC",
        "Commit": snapshot.commit,
        "Lockfile": version.lock,
        "Used in": ", ".join(version.environments),
        "Tags": ", ".join(version.tags),
        "Contact": card.contact,
    }
    return [(name, value) for name, value in found.items() if value]


def metrics(version: Version) -> list[str]:
    evaluations = version.evaluations[:3]
    names = dict.fromkeys([*version.snapshot.metrics, *(name for item in evaluations for name in item.metrics)])
    sources = [version.snapshot.metrics, *(item.metrics for item in evaluations)]
    rows = [[name, *(source.get(name, "") for source in sources)] for name in names]
    own = "Validation" if version.snapshot.manifest["model"]["target"] else "Value"
    return table(["Metric", own, *(item.node for item in evaluations)], rows)


def clusters(version: Version) -> list[str]:
    if not version.report.get("clusters"):
        return []
    found = Clustering.model_validate(version.report["clusters"])
    rows = [
        [cluster.name, cluster.rows, cluster.silhouette, "; ".join(traits_tell(found.traits, place))]
        for place, cluster in enumerate(found.clusters)
    ]
    return table(["Cluster", "Rows", "Silhouette", "What sets it apart"], rows)


def evaluation_sections(project: Project, evaluation: Evaluation) -> list[str]:
    snapshot = evaluation_get(project=project, node=evaluation.node, fingerprint=evaluation.fingerprint)
    report = snapshot.manifest.get("report") or {}
    lines = section(
        "What matters",
        table(["Feature", f"{report.get('metric')}, worse without it by"], [
            [item["feature"], item["loss"]] for item in report.get("losses", [])[:10]
        ]),
    )  # fmt: skip
    for grouping in report.get("groups", []):
        shown = list(metrics_sort(grouping["groups"][0]["metrics"], report["metric"]))[:4]
        rows = [
            [item["value"], item["rows"], *(item["metrics"].get(name, "") for name in shown)]
            for item in grouping["groups"]
        ]
        lines += section(f"By {grouping['column']}", table([grouping["column"], "Rows", *shown], rows))
    for compared in report.get("fairness", []):
        rows = [[FAIRNESS[name], value] for name, value in compared["measures"].items()]
        title = f"Fairness by {compared['column']}, for the outcome {compared['outcome']}"
        lines += section(title, table(["The group with the lowest rate, against the highest", "Ratio"], rows))
    return lines + section(
        "Warnings of the evaluation", [f"- {item['message']}" for item in report.get("warnings", [])]
    )
