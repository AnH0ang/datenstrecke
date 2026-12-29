use std::collections::HashMap;

use laravel::db;
use laravel::model::update;
use laravel::str::Uuid;

use super::finish;
use crate::jobs::BuildStep;
use crate::models::{Run, RunStep, StepStatus};

/// Asks for every step whose inputs are there, skips every step whose inputs will never be, and finishes the run when
/// nothing is left. It can be called at any time and as often as somebody likes.
pub async fn advance(run_id: Uuid) -> laravel::Result<()> {
    let ended = db::transaction(async |_| {
        // Two steps can end at the same moment, and then only one of them may ask for what comes next.
        let run = Run::query()
            .filter(Run::id.eq(run_id))
            .lock_for_update()
            .first()
            .await?;
        let Some(mut run) = run.filter(|run| run.status.is_active()) else {
            return Ok(false);
        };
        let steps = run.steps().order_by(RunStep::position).get().await?;
        let mut known: HashMap<String, StepStatus> =
            steps.iter().map(|step| (step.node.clone(), step.status)).collect();
        let mut open = false;

        for mut step in steps.into_iter().filter(|step| step.status.is_open()) {
            let needs: Vec<_> = step.needs.iter().filter_map(|need| known.get(need).copied()).collect();
            let skipped = if run.cancelled_at.is_some() && step.status != StepStatus::Running {
                Some("the run was cancelled")
            } else if step.status == StepStatus::Queued
                && needs.iter().any(|status| !status.is_good() && !status.is_open())
            {
                Some("upstream failed")
            } else {
                None
            };

            if let Some(reason) = skipped {
                update!(step {
                    status: StepStatus::Skipped,
                    error: reason,
                    finished_at: laravel::now()
                })
                .await?;
                known.insert(step.node.clone(), StepStatus::Skipped);
                continue;
            }

            open = true;

            if step.status == StepStatus::Queued
                && step.dispatched_at.is_none()
                && needs.iter().all(|need| need.is_good())
            {
                update!(step {
                    dispatched_at: laravel::now()
                })
                .await?;
                BuildStep {
                    run_id,
                    node: step.node.clone(),
                }
                .dispatch()
                .on_queue(&step.pool)
                .await?;
            }
        }

        if !open {
            finish::finish(&mut run).await?;
        }

        Ok(!open)
    })
    .await?;

    if ended {
        finish::announce(run_id).await?;
    }

    Ok(())
}
