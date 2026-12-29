use datenstrecke_engine::flow::Duration;
use datenstrecke_engine::plan::{Action as Planned, Plan, Step};
use datenstrecke_engine::python::Python;
use laravel::db;
use laravel::model::{create, update};
use laravel::str::Uuid;

use crate::models::{Action, Pool, Run, RunPlan, RunStatus, RunStep, StepStatus};
use crate::services::{blocking, engine};
use crate::support::Problem;

/// A step without a limit of its own gets half a day.
const LONGEST: i64 = 12 * 60 * 60;

/// Computes the plan of a run and writes down its steps.
pub async fn plan(run_id: Uuid) -> laravel::Result<()> {
    let run = Run::query().with(Run::project).find(run_id).await?;
    let Some(mut run) = run.filter(|run| run.status.is_active()) else {
        return Ok(());
    };
    let started = run.started_at.unwrap_or_else(|| laravel::now().timestamp());
    update!(run {
        status: RunStatus::Running,
        started_at: Some(started)
    })
    .await?;

    let situation = run.situation().await?;
    let (targets, force) = (run.targets.to_vec(), run.force);
    let planned = blocking(move || {
        let question = engine::Question::Plan { targets, force };
        let answer = engine::ask(&situation, &question)?;
        let plan: Plan = serde_json::from_value(answer.value)?;

        // The worker that plans is mostly the one that builds.
        if plan
            .models(&*situation.project()?)
            .any(|step| step.pool == Pool::DEFAULT)
        {
            engine::Interpreter::new(&situation.slug, &situation.commit).expect_model();
        }

        Ok(plan)
    })
    .await;
    let plan = match planned {
        Ok(plan) => plan,
        Err(error) => match error.downcast_ref::<Problem>() {
            // The project is wrong, and another attempt changes nothing about that.
            Some(problem @ Problem::Refused(_)) => return fail(run_id, &problem.reason().message).await,
            _ => return Err(error),
        },
    };

    if !run.trigger.is_empty() && plan.work().next().is_none() {
        // A frequent trigger is cheap: nothing is stale, so nothing is recorded.
        tracing::info!(
            project = run.project.slug,
            trigger = run.trigger,
            "trigger had nothing to build"
        );
        run.delete().await?;

        return Ok(());
    }

    let (steps, work) = (plan.steps.len(), plan.work().count());
    record(&run, plan).await?;
    tracing::info!(run = %run.id, project = run.project.slug, steps, work, "run planned");

    super::advance(run_id).await
}

async fn record(run: &Run, plan: Plan) -> laravel::Result<()> {
    let rows: Vec<_> = plan
        .steps
        .iter()
        .enumerate()
        .map(|(position, step)| {
            laravel::model::row!(RunStep {
                run_id: run.id,
                project_id: run.project_id,
                environment: &run.environment,
                node: &step.node,
                kind: &step.kind,
                outputs: step.outputs.clone(),
                stored: step.stored.clone(),
                needs: step.needs.clone(),
                position: i32::try_from(position).unwrap_or(i32::MAX),
                action: action_of(step),
                reason: &step.reason,
                fingerprint: &step.fingerprint,
                pool: &step.pool,
                retries: i32::try_from(step.retries).unwrap_or(i32::MAX),
                timeout_seconds: step.timeout.as_ref().map_or(LONGEST, Duration::seconds),
                status: if step.settled {
                    settled(step)
                } else {
                    StepStatus::Queued
                },
            })
        })
        .collect();

    db::transaction(async |_| {
        // A second attempt starts over.
        run.steps().delete().await?;
        RunPlan::query().filter(RunPlan::run_id.eq(run.id)).delete().await?;
        create!(RunPlan {
            run_id: run.id,
            plan: serde_json::to_value(&plan)?
        })
        .await?;
        RunStep::insert(rows).await?;

        Ok(())
    })
    .await
}

fn action_of(step: &Step) -> Action {
    match step.action {
        Planned::Build => Action::Build,
        Planned::Reuse => Action::Reuse,
        Planned::Inline => Action::Inline,
        Planned::Keep => Action::Keep,
    }
}

fn settled(step: &Step) -> StepStatus {
    match step.action {
        Planned::Inline => StepStatus::Inlined,
        Planned::Keep => StepStatus::Kept,
        Planned::Reuse | Planned::Build => StepStatus::Reused,
    }
}

impl From<&RunPlan> for laravel::Result<Plan> {
    fn from(stored: &RunPlan) -> Self {
        Ok(serde_json::from_value(stored.plan.clone())?)
    }
}

/// Ends a run that could not even be planned.
pub async fn fail(run_id: Uuid, reason: &str) -> laravel::Result<()> {
    let Some(mut run) = Run::query().with((Run::project, Run::created_by)).find(run_id).await? else {
        return Ok(());
    };
    let error: String = reason.chars().take(1000).collect();
    update!(run {
        status: RunStatus::Failed,
        error,
        finished_at: laravel::now()
    })
    .await?;
    tracing::warn!(run = %run.id, project = run.project.slug, "run could not be planned");

    super::notify::ended(&run).await
}
