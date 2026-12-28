from sqlalchemy import select

from datenstrecke.server.db import models as m
from datenstrecke.server.db.session import Session
from datenstrecke.server.domain.connections.services.channels import ChannelService
from datenstrecke.server.domain.projects.definitions import definition_get
from datenstrecke.server.domain.runs.queries.checks import checks_warned


async def run_notify(session: Session, run: m.Run, event: str, node: str = "") -> None:
    """Send an event of `prod` to the channels that the manifest names."""
    if run.environment != m.PROD:
        return
    manifest = (await definition_get(run.project, run.commit)).manifest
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
    failed = await session.execute(
        select(m.NodeExecution.node, m.NodeExecution.error)
        .where(m.NodeExecution.run_id == run.id, m.NodeExecution.status == "failed")
        .order_by(m.NodeExecution.position)
    )
    starter = f"trigger {run.trigger}" if run.trigger else run.starter
    lines = [f"Run {run.id}, started by {starter}", run.error, *(f"{name}: {error}" for name, error in failed)]
    lines += [f"{check.node}: {check.label}: {check.detail}" for check in await checks_warned(session, run)]
    text = "\n".join(line for line in lines if line)
    body = {"event": event, "project": slug, "run": str(run.id), "node": node, "environment": m.PROD}
    channels = ChannelService(session)
    for channel in await channels.of_project(run.project, manifest.notify.to):
        await channels.send(channel, title=titles[event], text=text, event=body)
    await session.commit()
