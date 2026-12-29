use datenstrecke_engine::checks::{CheckResult as Found, Severity as FoundSeverity, Status as FoundStatus};
use laravel::db;
use laravel::model::update;

use crate::models::{Approval, ApprovalStatus, CheckResult, CheckStatus, Run, RunStep, Severity, StepStatus, User};
use crate::services::{blocking, engine};
use crate::support::Problem;

/// Records what a person decided about the new snapshot of a dataset. `run` has its project loaded.
///
/// A step waits for every dataset that needs a decision. An approved one runs once more, which publishes its snapshots,
/// and a rejected one fails.
pub async fn decide(run: &Run, node: &str, approve: bool, comment: &str, actor: &User) -> laravel::Result<Approval> {
    let approval = db::transaction(async |_| {
        let waiting = run
            .approvals()
            .filter(Approval::node.eq(node) & Approval::status.eq(ApprovalStatus::Waiting))
            .lock_for_update()
            .first()
            .await?;
        let Some(mut approval) = waiting else {
            return Err(Problem::new("not_waiting", format!("{node} does not wait for an approval")).into());
        };
        update!(approval {
            status: if approve {
                ApprovalStatus::Approved
            } else {
                ApprovalStatus::Rejected
            },
            comment,
            decided_by_id: Some(actor.id),
            decided_at: laravel::now(),
        })
        .await?;
        let detail = format!("{} by {}", if approve { "approved" } else { "rejected" }, actor.label());
        let checks = run
            .check_results()
            .filter(CheckResult::node.eq(node) & CheckResult::status.eq(CheckStatus::Waiting));
        let found = checks.clone().get().await?;
        let status = if approve {
            CheckStatus::Passed
        } else {
            CheckStatus::Failed
        };
        update!(checks {
            status,
            detail: &detail
        })
        .await?;

        if approve {
            let found = found.into_iter().map(|check| CheckResult {
                detail: detail.clone(),
                ..check
            });
            keep(run, &approval, found).await?;
        }

        go_on(run, node, actor, comment).await?;

        Ok(approval)
    })
    .await?;
    super::advance(run.id).await?;

    Ok(approval)
}

/// The decision stays with the snapshot, so nobody is asked twice.
async fn keep(run: &Run, approval: &Approval, checks: impl Iterator<Item = CheckResult>) -> laravel::Result<()> {
    let results = checks
        .map(|check| Found {
            index: usize::try_from(check.place).unwrap_or_default(),
            severity: if check.severity == Severity::Error {
                FoundSeverity::Error
            } else {
                FoundSeverity::Warn
            },
            status: FoundStatus::Passed,
            node: check.node,
            key: check.key,
            kind: check.kind,
            label: check.label,
            detail: check.detail,
            value: check.value,
        })
        .collect::<Vec<_>>();
    let (shelf, node, fingerprint) = (
        engine::Shelf::from(&*run.project),
        approval.node.clone(),
        approval.fingerprint.clone(),
    );

    blocking(move || {
        Ok(engine::store(&shelf)?
            .put_checks(&node, &fingerprint, &results)
            .map_err(Problem::from)?)
    })
    .await
}

/// Lets the step go on once the last of its datasets has a decision.
async fn go_on(run: &Run, node: &str, actor: &User, comment: &str) -> laravel::Result<()> {
    let step = run
        .steps()
        .filter(db::raw!("outputs @> to_jsonb({node}::text)"))
        .first()
        .await?;
    let Some(mut step) = step.filter(|step| step.status == StepStatus::Waiting) else {
        return Ok(());
    };
    let of_step = || run.approvals().filter(Approval::node.is_in(step.outputs.to_vec()));

    if of_step()
        .filter(Approval::status.eq(ApprovalStatus::Waiting))
        .exists()
        .await?
    {
        return Ok(());
    }

    if let Some(rejected) = of_step()
        .filter(Approval::status.eq(ApprovalStatus::Rejected))
        .first()
        .await?
    {
        let comment = if comment.is_empty() {
            String::new()
        } else {
            format!(": {comment}")
        };
        let error = format!("{} rejected by {}{comment}", rejected.node, actor.label());
        update!(step {
            status: StepStatus::Failed,
            error,
            finished_at: laravel::now()
        })
        .await?;
    } else {
        update!(step {
            status: StepStatus::Queued,
            dispatched_at: None
        })
        .await?;
    }

    Ok(())
}

impl RunStep {
    /// Whether it failed because of what is in the data, and not because of an error.
    pub fn failed_checks(&self) -> bool {
        self.status == StepStatus::Failed && self.error.starts_with("checks failed")
    }
}
