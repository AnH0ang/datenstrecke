from datenstrecke.connections.services import channel_send
from datenstrecke.projects.models import PROD
from datenstrecke.projects.selectors.projects import definition_get
from datenstrecke.runs.models import NodeExecution, Run
from datenstrecke.runs.selectors.checks import check_list_warned


def run_notify(*, run: Run, event: str, node: str = "") -> None:
    """Send an event of `prod` to the channels that the manifest names."""
    if run.environment != PROD:
        return
    manifest = definition_get(project=run.project, ref=run.commit).manifest
    if manifest is None or manifest.notify is None or event not in manifest.notify.when:
        return
    slug = run.project.slug
    titles = {
        "run_failed": f"{slug}: a run failed in prod",
        "check_failed": f"{slug}: a check failed in prod",
        "check_warned": f"{slug}: a check warns in prod",
        "run_succeeded": f"{slug}: a run succeeded in prod",
        "approval_waiting": f"{slug}: {node} waits for an approval",
    }
    starter = f"trigger {run.trigger}" if run.trigger else run.created_by.label
    failed = [f"{item.node}: {item.error}" for item in run.nodes.filter(status=NodeExecution.Status.FAILED)]
    warned = [f"{item.node}: {item.label}: {item.detail}" for item in check_list_warned(run=run)]
    lines = [f"Run {run.id}, started by {starter}", run.error, *failed, *warned]
    text = "\n".join(line for line in lines if line)
    body = {"event": event, "project": slug, "run": str(run.id), "node": node, "environment": PROD}
    for channel in run.project.channels.filter(name__in=manifest.notify.to):
        channel_send(channel=channel, title=titles[event], text=text, event=body)
