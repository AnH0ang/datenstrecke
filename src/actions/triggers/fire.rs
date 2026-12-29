use datenstrecke_engine::flow::manifest::Trigger as Written;
use laravel::db;
use laravel::model::update;
use laravel::time::Timestamp;

use super::next_time;
use crate::access::PROD;
use crate::actions::runs::NewRun;
use crate::models::{Project, Run, RunStatus, Trigger, User};
use crate::support::Problem;

/// The trigger as it is on `main`, if it is still there.
async fn written(project: &Project, name: &str) -> laravel::Result<Option<Written>> {
    let definition = project.definition(PROD).await?;
    let manifest = definition
        .manifest
        .as_ref()
        .ok_or_else(|| Problem::new("invalid_project", "The manifest on main cannot be read"))?;

    Ok(manifest.triggers.get(name).cloned())
}

fn wanted(trigger: Written) -> NewRun {
    NewRun {
        environment: PROD.to_owned(),
        targets: trigger.build,
        params: trigger.params.into_iter().collect(),
        ..NewRun::default()
    }
}

/// Starts what a trigger starts, now and as the person who asks.
pub async fn run(project: &Project, name: &str, actor: &User) -> laravel::Result<Run> {
    let found = written(project, name)
        .await?
        .ok_or_else(|| Problem::new("unknown_trigger", format!("No trigger {name} on main")))?;

    wanted(found).start(project, actor).await
}

/// Starts what is due. This runs every minute, and two of them at the same time share the work.
pub async fn fire_due() -> laravel::Result<()> {
    let due = db::transaction(async |_| {
        let now = laravel::now();
        let due = Trigger::query()
            .filter(Trigger::paused.eq(false) & Trigger::next_run_at.le(now))
            .with(Trigger::project)
            .lock_for_update()
            .skip_locked()
            .get()
            .await?;
        let mut claimed = Vec::new();

        for mut trigger in due {
            let found = match written(&trigger.project, &trigger.name).await {
                Ok(found) => found,
                Err(error) => {
                    // It stays due, and starts as soon as the manifest can be read.
                    tracing::warn!(
                        project = trigger.project.slug,
                        trigger = trigger.name,
                        "trigger could not be read: {error}"
                    );
                    continue;
                }
            };
            // Whatever comes of it, the same moment does not come twice.
            let next = found.as_ref().map(next_time).transpose()?.flatten();
            let scheduled = trigger.next_run_at;
            update!(trigger { next_run_at: next }).await?;
            claimed.extend(
                found
                    .zip(scheduled)
                    .map(|(found, scheduled)| (trigger, found, scheduled)),
            );
        }

        Ok(claimed)
    })
    .await?;

    for (trigger, found, scheduled) in due {
        // One trigger that cannot start says nothing about the others.
        if let Err(error) = fire(&trigger, found, scheduled).await {
            tracing::warn!(
                project = trigger.project.slug,
                trigger = trigger.name,
                "trigger could not start: {error}"
            );
        }
    }

    Ok(())
}

/// The run belongs to the account of the triggers, and never to who wrote the trigger.
async fn fire(trigger: &Trigger, found: Written, scheduled: Timestamp) -> laravel::Result<()> {
    let project = &trigger.project;
    let going = project
        .runs()
        .filter(Run::trigger.eq(&trigger.name) & Run::status.is_in(RunStatus::ACTIVE))
        .exists()
        .await?;

    if going {
        tracing::info!(
            project = project.slug,
            trigger = trigger.name,
            "trigger skipped, because its last run still goes on"
        );
        return Ok(());
    }

    let account = User::query()
        .filter(User::project_id.eq(Some(project.id)) & User::built_in.eq(true))
        .first_or_fail()
        .await?;
    let run_date = scheduled.to_zoned_datetime(laravel::now().time_zone().clone()).date();
    let run = NewRun {
        run_date: Some(run_date),
        trigger: trigger.name.clone(),
        ..wanted(found)
    };
    run.start(project, &account).await?;

    Ok(())
}
