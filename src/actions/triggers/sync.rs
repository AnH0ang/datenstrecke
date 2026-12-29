use datenstrecke_engine::flow::manifest::Trigger as Written;
use laravel::db;
use laravel::model::{create, update};
use laravel::time::Timestamp;

use crate::access::PROD;
use crate::models::{Project, Trigger};
use crate::support::Problem;

/// Brings the table up to date with the manifest on `main`. A trigger that was paused stays so.
pub async fn sync(project: &Project) -> laravel::Result<()> {
    let definition = project.definition(PROD).await?;
    let written = definition.manifest.as_ref().map(|manifest| &manifest.triggers);

    db::transaction(async |_| {
        let known = project.triggers().lock_for_update().get().await?;

        for trigger in known
            .iter()
            .filter(|trigger| written.is_none_or(|written| !written.contains_key(&trigger.name)))
        {
            trigger.clone().delete().await?;
        }

        for (name, trigger) in written.into_iter().flatten() {
            let (cron, timezone) = (trigger.cron.trim(), &trigger.timezone);
            let old = known.iter().find(|known| known.name == *name);

            match old {
                Some(old) if old.cron == cron && old.timezone == *timezone => {}
                Some(old) => {
                    let mut old = old.clone();
                    update!(old {
                        cron,
                        timezone,
                        next_run_at: next_time(trigger)?
                    })
                    .await?;
                }
                None => {
                    let next_run_at = next_time(trigger)?;
                    create!(Trigger {
                        project_id: project.id,
                        name,
                        cron,
                        timezone,
                        next_run_at
                    })
                    .await?;
                }
            }
        }

        Ok(())
    })
    .await
}

/// When a trigger fires next. A schedule such as the 30th of February never does.
pub fn next_time(trigger: &Written) -> Result<Option<Timestamp>, Problem> {
    let text = format!("{} {}", trigger.cron.trim(), trigger.timezone);
    let cron = cronexpr::parse_crontab(&text)
        .map_err(|error| Problem::new("invalid_cron", format!("{} is no schedule: {error}", trigger.cron)))?;
    let now = laravel::now().timestamp().to_string();

    Ok(cron
        .find_next(now.as_str())
        .ok()
        .and_then(|next| next.timestamp().to_string().parse().ok()))
}
