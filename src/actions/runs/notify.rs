use datenstrecke_engine::flow::manifest::Event;

use crate::access::PROD;
use crate::jobs::SendNotice;
use crate::models::{Channel, Run, RunStatus, RunStep, StepStatus};
use crate::services::{blocking, engine};

/// Tells the channels how a run ended.
pub(super) async fn ended(run: &Run) -> laravel::Result<()> {
    let failed = match run.status {
        RunStatus::Succeeded => return send(run, Event::RunSucceeded, "", &[]).await,
        RunStatus::Failed => run.steps().filter(RunStep::status.eq(StepStatus::Failed)).get().await?,
        _ => return Ok(()),
    };
    let event = if failed.iter().any(RunStep::failed_checks) {
        Event::CheckFailed
    } else {
        Event::RunFailed
    };

    send(run, event, "", &failed.into_iter().collect::<Vec<_>>()).await
}

pub(super) async fn waiting(run: &Run, node: &str) -> laravel::Result<()> {
    send(run, Event::ApprovalWaiting, node, &[]).await
}

/// Sends an event of `prod` to the channels that the manifest names.
async fn send(run: &Run, event: Event, node: &str, failed: &[RunStep]) -> laravel::Result<()> {
    if run.environment != PROD {
        return Ok(());
    }

    let (slug, commit) = (run.project.slug.clone(), run.commit.clone());
    let notify = blocking(move || {
        Ok(engine::project(&slug, &commit)?
            .manifest
            .as_ref()
            .and_then(|manifest| manifest.notify.clone()))
    })
    .await?;
    let Some(notify) = notify.filter(|notify| notify.when.contains(&event)) else {
        return Ok(());
    };
    let (slug, name) = (&run.project.slug, serde_json::to_value(event)?);
    let title = match event {
        Event::RunFailed => format!("{slug}: a run failed in prod"),
        Event::CheckFailed => format!("{slug}: a check failed in prod"),
        Event::RunSucceeded => format!("{slug}: a run succeeded in prod"),
        Event::ApprovalWaiting => format!("{slug}: {node} waits for an approval"),
    };
    let starter = if run.trigger.is_empty() {
        run.created_by.label().to_owned()
    } else {
        format!("trigger {}", run.trigger)
    };
    let lines = [format!("Run {}, started by {starter}", run.id), run.error.clone()]
        .into_iter()
        .chain(failed.iter().map(|step| format!("{}: {}", step.node, step.error)))
        .filter(|line| !line.is_empty());
    let text = lines.collect::<Vec<_>>().join("\n");
    let body = serde_json::json!({
        "event": name, "project": slug, "run": run.id, "node": node, "environment": PROD,
    });

    for channel in run
        .project
        .channels()
        .filter(Channel::name.is_in(notify.to))
        .get()
        .await?
    {
        SendNotice {
            channel,
            title: title.clone(),
            text: text.clone(),
            event: body.clone(),
        }
        .dispatch()
        .await?;
    }

    Ok(())
}
