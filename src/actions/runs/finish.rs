use std::collections::HashSet;

use laravel::model::update;
use laravel::str::Uuid;

use super::notify;
use crate::models::{Approval, ApprovalStatus, Run, RunStatus, RunStep, StepStatus};

/// Writes down how a run ended, once none of its steps is open.
pub(super) async fn finish(run: &mut Run) -> laravel::Result<()> {
    let waiting = run.approvals().filter(Approval::status.eq(ApprovalStatus::Waiting));
    update!(waiting {
        status: ApprovalStatus::Expired
    })
    .await?;
    let mut broken = HashSet::new();

    for mut step in run.steps().order_by(RunStep::position).get().await? {
        // A step that was current is skipped as well when something that it reads has failed now.
        if step.status == StepStatus::Reused && step.needs.iter().any(|need| broken.contains(need)) {
            update!(step {
                status: StepStatus::Skipped,
                error: "upstream failed"
            })
            .await?;
        }

        if !step.status.is_good() {
            broken.insert(step.node.clone());
        }
    }

    let status = match (run.cancelled_at, broken.is_empty() && run.error.is_empty()) {
        (Some(_), _) => RunStatus::Cancelled,
        (None, true) => RunStatus::Succeeded,
        (None, false) => RunStatus::Failed,
    };
    update!(run {
        status,
        finished_at: laravel::now()
    })
    .await?;

    Ok(())
}

pub(super) async fn announce(run_id: Uuid) -> laravel::Result<()> {
    let run = Run::query()
        .with((Run::project, Run::created_by))
        .find_or_fail(run_id)
        .await?;
    tracing::info!(
        run = %run.id,
        project = run.project.slug,
        environment = run.environment,
        status = ?run.status,
        seconds = run.duration(),
        "run finished"
    );

    notify::ended(&run).await
}
