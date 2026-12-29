use datenstrecke_engine::checks::CheckResult as Found;
use datenstrecke_engine::checks::{Severity as FoundSeverity, Status as FoundStatus};
use datenstrecke_engine::run::{Status, StepResult};
use laravel::db;
use laravel::model::{create, row, update};

use super::notify;
use crate::actions::snapshots;
use crate::models::{Approval, ApprovalStatus, CheckResult, CheckStatus, Run, RunStep, Severity, StepStatus, User};

/// Records the snapshots and the checks of a step, and moves the pointers of its datasets together.
pub(super) async fn record(step: &RunStep, result: StepResult) -> laravel::Result<()> {
    let run = &step.run;
    let manifests = snapshots::manifests(&run.project, &step.stored, &step.fingerprint).await?;
    let complete = manifests.len() == step.stored.len();
    let mut step = step.clone();

    db::transaction(async |_| {
        let mut recorded = Vec::new();

        for manifest in manifests {
            recorded.push(snapshots::record(run, &manifest).await?);
        }

        run.check_results()
            .filter(CheckResult::node.is_in(step.outputs.to_vec()))
            .delete()
            .await?;
        CheckResult::insert(
            result
                .checks
                .iter()
                .map(|check| row_of(run, &step.fingerprint, check))
                .collect::<Vec<_>>(),
        )
        .await?;
        let status = status_of(result.status);
        update!(step {
            status,
            rows: result.rows.and_then(|rows| i64::try_from(rows).ok()),
            peak_memory: result.peak_memory.and_then(|bytes| i64::try_from(bytes).ok()),
            error: &result.error,
            finished_at: (status != StepStatus::Waiting).then(|| laravel::now().timestamp()),
        })
        .await?;

        if status == StepStatus::Waiting {
            return ask(run, &step, &result.checks).await;
        }

        if status.is_good() && complete {
            let actor = approver(run, &step).await?;
            let actor = actor.as_ref().unwrap_or(&run.created_by);

            for snapshot in &recorded {
                snapshots::point(&run.project, &run.environment, snapshot, actor).await?;
            }
        }

        Ok(())
    })
    .await
}

/// Lets people know that a new snapshot waits for them.
async fn ask(run: &Run, step: &RunStep, checks: &[Found]) -> laravel::Result<()> {
    for check in checks.iter().filter(|check| check.status == FoundStatus::Waiting) {
        let approval = create!(Approval {
            run_id: run.id,
            node: &check.node,
            fingerprint: &step.fingerprint,
            status: ApprovalStatus::Waiting,
            ..
        });
        Approval::update_or_create(Approval::run_id.eq(run.id) & Approval::node.eq(&check.node), approval).await?;
        notify::waiting(run, &check.node).await?;
    }

    Ok(())
}

/// Who has let the snapshots through. The pointers move in their name.
async fn approver(run: &Run, step: &RunStep) -> laravel::Result<Option<User>> {
    let approval = run
        .approvals()
        .filter(Approval::node.is_in(step.outputs.to_vec()) & Approval::status.eq(ApprovalStatus::Approved))
        .with(Approval::decided_by)
        .first()
        .await?;

    Ok(approval.and_then(|approval| approval.decided_by.as_ref().cloned()))
}

fn row_of(run: &Run, fingerprint: &str, check: &Found) -> impl laravel::model::IntoRow<CheckResult> + use<> {
    let cut = |text: &str| text.chars().take(500).collect::<String>();

    row!(CheckResult {
        project_id: run.project_id,
        environment: &run.environment,
        node: &check.node,
        fingerprint,
        run_id: Some(run.id),
        key: &check.key,
        place: i32::try_from(check.index).unwrap_or(i32::MAX),
        kind: &check.kind,
        label: cut(&check.label),
        severity: match check.severity {
            FoundSeverity::Error => Severity::Error,
            FoundSeverity::Warn => Severity::Warn,
        },
        status: match check.status {
            FoundStatus::Passed => CheckStatus::Passed,
            FoundStatus::Failed => CheckStatus::Failed,
            FoundStatus::Waiting => CheckStatus::Waiting,
        },
        detail: cut(&check.detail),
        value: check.value,
    })
}

fn status_of(status: Status) -> StepStatus {
    match status {
        Status::Built => StepStatus::Built,
        Status::Reused => StepStatus::Reused,
        Status::Kept => StepStatus::Kept,
        Status::Inlined => StepStatus::Inlined,
        Status::Waiting => StepStatus::Waiting,
        Status::Failed => StepStatus::Failed,
        Status::Skipped => StepStatus::Skipped,
    }
}
