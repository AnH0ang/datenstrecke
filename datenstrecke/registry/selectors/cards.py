"""The card of a model: what people wrote about it, and what is known about it anyway, on one page."""

from typing import Any

from datenstrecke.core.exceptions import NotFoundError
from datenstrecke.engine.learning.forecasting.timeline import Timeline
from datenstrecke.engine.learning.metrics import metrics_sort
from datenstrecke.engine.learning.unlabeled.clustering import Clustering
from datenstrecke.engine.learning.unlabeled.traits import traits_tell
from datenstrecke.projects.models import Project
from datenstrecke.registry.documents.content import Document, Section, Table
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


def model_card_document(*, project: Project, node: str, fingerprint: str) -> Document:
    """The card of one version, to be kept beside a decision or handed to somebody outside."""
    versions = model_version_list(project=project, node=node)
    version = next((item for item in versions if item.snapshot.fingerprint == fingerprint), None)
    if version is None:
        raise NotFoundError
    card, manifest = model_card_get(project=project, node=node), version.snapshot.manifest
    evaluation = version.evaluations[0] if version.evaluations else None
    report: dict[str, Any] = {}
    if evaluation:
        found = evaluation_get(project=project, node=evaluation.node, fingerprint=evaluation.fingerprint)
        report = found.manifest.get("report") or {}
    # Of more than two classes, each has curves of its own. The first one stands for them.
    classes = report.get("class_curves") or {}
    outcome = next(iter(classes), next(iter(report.get("outcomes", [])), ""))
    return Document(
        title=f"{node}, version {manifest['model']['version']}",
        subtitle=f"{project.slug}, trained at {version.snapshot.built_at:%Y-%m-%d %H:%M} UTC",
        figures=[*(evaluation.metrics if evaluation else version.snapshot.metrics).items()][:4],
        sections=[
            Section("Purpose", card.purpose or "Nobody has written it down yet."),
            Section("Limitations", card.limitations or "Nobody has written them down yet."),
            Section("Facts", table=Table(["What", "Value"], facts(project, version, card))),
            Section("Parameters", table=Table(["Name", "Value"], [*map(list, manifest["model"]["params"].items())])),
            Section("Metrics", table=metrics(version)),
            Section("Clusters", table=clusters(version)),
            *evaluation_sections(report),
            Section("Warnings", points=[warning["message"] for warning in version.warnings]),
            Section(
                "Checks", points=[f"{check.label}: {check.status}. {check.detail}".rstrip() for check in version.checks]
            ),
            Section("Notes", version.text),
        ],
        curves=classes.get(outcome) or report.get("curves") or {},
        outcome=outcome,
        source=evaluation.node if evaluation else "",
    )


def facts(project: Project, version: Version, card: ModelCard) -> list[list[Any]]:
    snapshot, model = version.snapshot, version.snapshot.manifest["model"]
    timeline = Timeline.model_validate(model["timeline"]) if model.get("timeline") else None
    found = {
        "Project": project.slug,
        "Predicts": f"{model['target']}, a {model['task']}" if model["target"] and not timeline else "",
        "Forecasts": f"{model['target']}, {ahead_said(timeline)}" if timeline else "",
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
    return [[name, value] for name, value in found.items() if value]


def ahead_said(timeline: Timeline) -> str:
    """Such as `the next 7 days, for each station_id`."""
    apart = f", for each {' and '.join(timeline.series)}" if timeline.series else ""
    return f"the next {timeline.pace.said(timeline.horizon)}{apart}"


def metrics(version: Version) -> Table:
    newest: dict[str, Evaluation] = {}
    for item in version.evaluations:
        newest.setdefault(item.node, item)
    evaluations = [*newest.values()][:3]
    names = dict.fromkeys([*version.snapshot.metrics, *(name for item in evaluations for name in item.metrics)])
    sources = [version.snapshot.metrics, *(item.metrics for item in evaluations)]
    rows = [[name, *(source.get(name, "") for source in sources)] for name in names]
    own = "Validation" if version.snapshot.manifest["model"]["target"] else "Value"
    return Table(["Metric", own, *(item.node for item in evaluations)], rows)


def clusters(version: Version) -> Table | None:
    if not version.report.get("clusters"):
        return None
    found = Clustering.model_validate(version.report["clusters"])
    rows = [
        [cluster.name, cluster.rows, cluster.silhouette, "; ".join(traits_tell(found.traits, place))]
        for place, cluster in enumerate(found.clusters)
    ]
    return Table(["Cluster", "Rows", "Silhouette", "What sets it apart"], rows)


def evaluation_sections(report: dict[str, Any]) -> list[Section]:
    """What the newest evaluation found out: what matters, for whom the model works, and how it treats groups."""
    losses = [(item["feature"], item["loss"]) for item in report.get("losses", [])[:10]]
    head = ["Feature", f"{report.get('metric')}, worse without it by"]
    sections = [Section("What matters", table=Table(head, [*map(list, losses)]), bars=losses)]
    for grouping in report.get("groups", []):
        shown = list(metrics_sort(grouping["groups"][0]["metrics"], report["metric"]))[:4]
        rows = [
            [item["value"], item["rows"], *(item["metrics"].get(name, "") for name in shown)]
            for item in grouping["groups"]
        ]
        sections.append(Section(f"By {grouping['column']}", table=Table([grouping["column"], "Rows", *shown], rows)))
    for compared in report.get("fairness", []):
        rows = [[FAIRNESS[name], value] for name, value in compared["measures"].items()]
        title = f"Fairness by {compared['column']}, for the outcome {compared['outcome']}"
        table = Table(["The group with the lowest rate, against the highest", "Ratio"], rows)
        sections.append(Section(title, table=table))
    warnings = [item["message"] for item in report.get("warnings", [])]
    return [*sections, Section("Warnings of the evaluation", points=warnings)]
