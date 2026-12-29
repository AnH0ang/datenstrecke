use std::sync::Arc;
use std::sync::atomic::{AtomicBool, Ordering};
use std::time::Duration;

use datenstrecke_engine::plan::{Action as Planned, Plan};
use datenstrecke_engine::run::{self, Order, Status, StepResult};
use laravel::cache;
use laravel::model::update;
use laravel::prelude::*;
use laravel::str::Uuid;

use super::record::record;
use crate::models::{Approval, ApprovalStatus, Run, RunStep, StepStatus};
use crate::services::blocking;
use crate::services::engine::{Interpreter, Logs, Situation};

/// How often a step looks whether it should stop, and says that it still has its lock.
const BEAT: Duration = Duration::from_secs(1);

/// What became of one attempt at a step.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Attempted {
    /// It has ended, or waits for a person.
    Done,
    /// The infrastructure has failed, and the step may try again.
    Again,
}

/// Builds one step and records what it left.
pub async fn execute(run_id: Uuid, node: &str) -> laravel::Result<Attempted> {
    let step = RunStep::query()
        .filter(RunStep::run_id.eq(run_id) & RunStep::node.eq(node))
        .with(RunStep::run.with((Run::project, Run::created_by, Run::plan)))
        .first()
        .await?;
    // A job can arrive twice, or after the run has gone.
    let Some(mut step) = step.filter(|step| step.status.is_open() && step.status != StepStatus::Waiting) else {
        return Ok(Attempted::Done);
    };

    if step.run.cancelled_at.is_some() {
        return Ok(Attempted::Done);
    }

    let started = step.started_at.unwrap_or_else(|| laravel::now().timestamp());
    update!(step { status: StepStatus::Running, attempts += 1, started_at: Some(started) }).await?;
    let approved = step
        .run
        .approvals()
        .filter(Approval::node.is_in(step.outputs.to_vec()) & Approval::status.eq(ApprovalStatus::Approved))
        .pluck(Approval::node)
        .await?;
    let result = attempt(&step, approved).await?;

    if step.attempts <= step.retries && result.retryable {
        tracing::warn!(run = %run_id, node, attempt = step.attempts, error = result.error, "step attempt failed");
        update!(step {
            status: StepStatus::Queued,
            error: result.error
        })
        .await?;

        return Ok(Attempted::Again);
    }

    // An error of project code can quote data, so its text stays in the log of the run.
    tracing::info!(run = %run_id, node, status = ?result.status, rows = result.rows, seconds = result.duration, "step finished");
    record(&step, result).await?;

    Ok(Attempted::Done)
}

async fn attempt(step: &RunStep, approved: Vec<String>) -> laravel::Result<StepResult> {
    let run = &step.run;
    let stored = run.plan.as_ref().or_abort(404)?;
    let plan: Plan = <laravel::Result<Plan>>::from(stored)?;
    let situation = run.situation().await?;
    let (stop, seconds) = (Arc::new(AtomicBool::new(false)), step.timeout_seconds);
    // Two runs that need the same snapshots do not compute them twice. The second waits, and then finds them.
    let lock = cache::lock(
        &format!("build:{}:{}:{}", step.project_id, step.node, step.fingerprint),
        1.minute(),
    )?;

    while !lock.acquire().await? {
        if cancelled(run.id).await? {
            return Ok(stopped(&plan, &step.node, "the run was cancelled"));
        }

        tokio::time::sleep(BEAT).await;
    }

    let work = Work {
        situation,
        node: step.node.clone(),
        attempt: step.attempts,
        approved,
        run: run.id.to_string(),
        stop: Arc::clone(&stop),
    };
    let mut work = std::pin::pin!(blocking({
        let plan = plan.clone();
        move || work.done(&plan)
    }));
    let limit = tokio::time::Instant::now() + Duration::from_secs(seconds.unsigned_abs());
    let mut beat = tokio::time::interval(BEAT);
    let mut beats: u32 = 0;
    let result = loop {
        tokio::select! {
            result = &mut work => break result,
            _ = beat.tick() => {
                beats += 1;

                if beats.is_multiple_of(20) {
                    lock.refresh().await?;
                }

                let reason = if tokio::time::Instant::now() > limit {
                    format!("stopped after {seconds} seconds, which is its timeout")
                } else if cancelled(run.id).await? {
                    "the run was cancelled".to_owned()
                } else {
                    continue;
                };
                // Python is killed. What Polars computes at this moment goes on for a while, and nobody reads it.
                stop.store(true, Ordering::Relaxed);

                break Ok(stopped(&plan, &step.node, &reason));
            }
        }
    };
    lock.release().await?;

    result
}

async fn cancelled(run_id: Uuid) -> laravel::Result<bool> {
    Ok(Run::query()
        .filter(Run::id.eq(run_id))
        .value(Run::cancelled_at)
        .await?
        .is_none_or(|at| at.is_some()))
}

fn stopped(plan: &Plan, node: &str, reason: &str) -> StepResult {
    let step = plan.step(node).expect("the steps of a run are those of its plan");

    StepResult {
        error: reason.to_owned(),
        status: Status::Failed,
        ..StepResult::skipped(step)
    }
}

/// One attempt, as a thread does it.
struct Work {
    situation: Situation,
    node: String,
    attempt: i32,
    approved: Vec<String>,
    run: String,
    stop: Arc<AtomicBool>,
}

impl Work {
    fn done(self, plan: &Plan) -> laravel::Result<StepResult> {
        let logs = Arc::new(Logs::open(&self.situation.shelf, &self.run, &self.node)?);
        // After an approval the step runs once more: it finds its snapshots, writes what lives outside and publishes.
        let resumed = !self.approved.is_empty();

        if resumed {
            logs.line("Approved");
        } else if self.attempt > 1 {
            logs.line(&format!("Attempt {}", self.attempt));
        }

        let python = Interpreter::new(&self.situation.slug, &self.situation.commit).adjusted({
            let (logs, stop) = (Arc::clone(&logs), self.stop);
            move |host| {
                let logs = Arc::clone(&logs);
                host.logging(move |line| logs.line(line))
                    .cancelled_by(Arc::clone(&stop))
            }
        });
        let workspace = self
            .situation
            .workspace_with(Arc::new(python))?
            .under(plan.fingerprints());
        let mut step = plan.step(&self.node).or_abort(404)?.clone();
        let forced = plan.forced(&self.node);
        let mut there = true;

        for dataset in &step.stored {
            there &= workspace
                .store
                .manifest(dataset, &step.fingerprint)
                .map_err(crate::support::Problem::from)?
                .is_some();
        }

        // Another run has built it meanwhile.
        if there && (resumed || !forced) {
            step.action = Planned::Reuse;
        }

        let order = Order {
            commit: self.situation.commit.clone(),
            approved: self.approved,
            forced,
        };
        let mut result = run::step(&workspace, &step, &order);

        if !result.error.is_empty() {
            logs.line(&result.error);
        }

        if resumed
            && result.status == Status::Reused
            && plan.step(&self.node).is_some_and(|step| step.action == Planned::Build)
        {
            result.status = Status::Built;
        }

        Ok(result)
    }
}

/// Ends a step whose job was lost more often than anybody should try, for example because it needs too much memory.
pub async fn fail_step(run_id: Uuid, node: &str, reason: &str) -> laravel::Result<()> {
    let step = RunStep::query()
        .filter(RunStep::run_id.eq(run_id) & RunStep::node.eq(node))
        .first()
        .await?;

    if let Some(mut step) = step.filter(|step| step.status.is_open()) {
        update!(step {
            status: StepStatus::Failed,
            error: reason,
            finished_at: laravel::now()
        })
        .await?;
        tracing::error!(run = %run_id, node, "step failed after its last attempt");
    }

    super::advance(run_id).await
}
