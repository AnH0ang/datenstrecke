use laravel::db;
use laravel::prelude::*;
use laravel::str::Uuid;
use laravel::time::Timestamp;
use serde::Serialize;

use crate::access::{PROD, Reach, Scope};
use crate::http::middleware::Caller;
use crate::models::{Approval, ApprovalStatus, Run, RunStatus, RunStep, StepStatus};

#[derive(Serialize)]
pub struct Inbox {
    items: Vec<Item>,
}

#[derive(Clone, Copy, Serialize)]
#[serde(rename_all = "snake_case")]
enum Kind {
    Approval,
    Run,
    Check,
}

#[derive(Serialize)]
struct Item {
    kind: Kind,
    project: String,
    environment: String,
    run: Uuid,
    node: String,
    text: String,
    created_at: Timestamp,
    can_decide: bool,
}

/// Approvals that wait for the caller, and what is broken in `prod`.
pub async fn index(caller: Caller) -> laravel::Result<Json<Inbox>> {
    let mut items = waiting(&caller).await?;
    items.extend(broken(&caller).await?);
    items.sort_by_key(|item| std::cmp::Reverse(item.created_at));

    Ok(Json(Inbox { items }))
}

async fn waiting(caller: &Caller) -> laravel::Result<Vec<Item>> {
    let readable = Run::project.exists_where(caller.grants.reach(Scope::ProjectRead, "").condition());
    let approvals = Approval::query()
        .filter(Approval::status.eq(ApprovalStatus::Waiting) & Approval::run.exists_where(readable))
        .with(Approval::run.with(Run::project))
        .get()
        .await?;

    Ok(approvals
        .into_iter()
        .map(|approval| Item {
            kind: Kind::Approval,
            project: approval.run.project.slug.clone(),
            environment: approval.run.environment.clone(),
            run: approval.run.id,
            text: format!("{} waits for an approval", approval.node),
            created_at: approval.created_at,
            can_decide: caller
                .grants
                .allow(Scope::RunApprove, &approval.run.project.slug, &approval.run.environment),
            node: approval.node.clone(),
        })
        .collect())
}

/// Projects whose last run in `prod` has failed. One that was cancelled says nothing.
async fn broken(caller: &Caller) -> laravel::Result<Vec<Item>> {
    let watched = caller.grants.reach(Scope::RunRead, PROD);

    if watched == Reach::Only(Vec::new()) {
        return Ok(Vec::new());
    }

    let last = db::raw!(
        "id IN (
            SELECT DISTINCT ON (project_id) id FROM runs
            WHERE environment = {PROD} AND finished_at IS NOT NULL AND status <> 'cancelled'
            ORDER BY project_id, finished_at DESC
        )"
    );
    let (readable, failed) = (
        caller.grants.reach(Scope::ProjectRead, "").condition(),
        RunStep::status.eq(StepStatus::Failed),
    );
    let runs = Run::query()
        .filter(last)
        .filter(Run::status.eq(RunStatus::Failed))
        .filter(Run::project.exists_where(readable & watched.condition()))
        .with((
            Run::project,
            Run::steps.query(|steps| steps.filter(failed).order_by(RunStep::position).limit(1)),
        ))
        .get()
        .await?;

    Ok(runs
        .into_iter()
        .map(|run| {
            let step = run.steps.first();
            let error = if run.error.is_empty() {
                "The run failed".to_owned()
            } else {
                run.error.clone()
            };

            Item {
                kind: if step.is_some_and(RunStep::failed_checks) {
                    Kind::Check
                } else {
                    Kind::Run
                },
                project: run.project.slug.clone(),
                environment: PROD.to_owned(),
                run: run.id,
                node: step.map(|step| step.node.clone()).unwrap_or_default(),
                text: step.map_or(error, |step| format!("{}: {}", step.node, step.error)),
                created_at: run.finished_at.unwrap_or(run.created_at),
                can_decide: false,
            }
        })
        .collect())
}
