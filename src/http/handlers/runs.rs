use laravel::http::Created;
use laravel::pagination::CursorPaginator;
use laravel::prelude::*;
use laravel::str::Uuid;
use laravel::time::civil::Date;
use serde_json::{Map, Value};

use crate::actions::runs::{self, NewRun};
use crate::http::middleware::{Caller, Environment};
use crate::http::resources::{RunDetail, RunResource, RunRow};
use crate::models::{Approval, Project, Run, RunStatus, RunStep, StepStatus};

#[derive(Clone, Copy, Debug, serde::Serialize, serde::Deserialize, Enum)]
#[serde(rename_all = "snake_case")]
pub enum Starter {
    Person,
    Trigger,
}

#[laravel::query]
pub struct RunFilters {
    /// One or more, separated by commas.
    #[default]
    status: String,
    starter: Option<Starter>,
    /// A transform or a dataset.
    #[default]
    node: String,
    #[default]
    trigger: String,
    #[default = 50]
    #[validate(between(1, 200))]
    limit: u32,
}

/// The runs of an environment, the newest first, each with how many of its steps are done.
pub async fn index(
    project: Project,
    Environment(environment): Environment,
    Query(filters): Query<RunFilters>,
) -> laravel::Result<Json<CursorPaginator<RunRow>>> {
    let statuses: Vec<RunStatus> = filters
        .status
        .split(',')
        .filter_map(|status| RunStatus::parse(status.trim()))
        .collect();
    let counted = RunStep::status.is_not_in([StepStatus::Inlined, StepStatus::Kept]);
    let done = RunStep::status.is_in([StepStatus::Built, StepStatus::Reused]);
    let page = project
        .runs()
        .filter(Run::environment.eq(&environment))
        .when(!statuses.is_empty(), |runs| runs.filter(Run::status.is_in(statuses)))
        .when(!filters.trigger.is_empty(), |runs| {
            runs.filter(Run::trigger.eq(&filters.trigger))
        })
        .when(!filters.node.is_empty(), |runs| {
            runs.filter(Run::touches(&filters.node))
        })
        .when_some(filters.starter, |runs, starter| match starter {
            Starter::Trigger => runs.filter(Run::trigger.ne("")),
            Starter::Person => runs.filter(Run::trigger.eq("")),
        })
        .with(Run::created_by)
        .with_count_where(Run::steps, counted)
        .order_by(Run::id.desc())
        .cursor_paginate(filters.limit.into())
        .await?;
    let ids: Vec<Uuid> = page.items().iter().map(|run| run.id).collect();
    let finished = RunStep::counts(&ids, done).await?;

    Ok(Json(page.map(|run| RunRow {
        node_count: run.steps.count(),
        node_done: finished.get(&run.id).copied().unwrap_or_default(),
        run: (&run).into(),
    })))
}

#[laravel::input]
#[validate(authenticated)]
pub struct StartRun {
    #[serde(default)]
    targets: Vec<String>,
    /// What is otherwise run only on request.
    #[serde(default)]
    include: Vec<String>,
    #[serde(default)]
    force: bool,
    #[serde(default)]
    params: Map<String, Value>,
    run_date: Option<Date>,
}

/// Starts a build in an environment. Without targets, it takes everything but what runs only on request.
pub async fn store(
    project: Project,
    caller: Caller,
    Environment(environment): Environment,
    Valid(input): Valid<StartRun>,
) -> laravel::Result<Created<RunResource>> {
    let wanted = NewRun {
        environment,
        targets: input.targets,
        include: input.include,
        force: input.force,
        params: input.params,
        run_date: input.run_date,
        trigger: String::new(),
    };
    let run = wanted.start(&project, &caller.user).await?;

    Ok(Created(shown(run.id).await?))
}

/// One run with its steps, checks and approvals, and how long the last build of each step took.
pub async fn show(
    project: Project,
    Params((_, id)): Params<(String, Uuid)>,
    Environment(environment): Environment,
) -> laravel::Result<Json<RunDetail>> {
    let run = project
        .runs()
        .filter(Run::environment.eq(&environment) & Run::id.eq(id))
        .with((
            Run::created_by,
            Run::steps.query(|steps| steps.order_by(RunStep::position)),
        ))
        .with((Run::check_results, Run::approvals.with(Approval::decided_by)))
        .first_or_fail()
        .await?;
    let nodes: Vec<_> = run.steps.iter().map(|step| step.node.clone()).collect();
    let usual = project.usual_durations(&nodes).await?;

    Ok(Json(RunDetail::new(&run, usual)))
}

/// Stops a run that is queued or running. The answer can come before the last step has stopped.
pub async fn cancel(
    project: Project,
    Params((_, id)): Params<(String, Uuid)>,
    Environment(environment): Environment,
) -> laravel::Result<Json<RunResource>> {
    let mut run = find(&project, &environment, id).await?;
    runs::cancel(&mut run).await?;

    Ok(Json(shown(id).await?))
}

/// A run of the environment that the caller was authorized for.
pub(super) async fn find(project: &Project, environment: &str, id: Uuid) -> laravel::Result<Run> {
    project
        .runs()
        .filter(Run::environment.eq(environment) & Run::id.eq(id))
        .with(Run::project)
        .first_or_fail()
        .await
}

pub(super) async fn shown(id: Uuid) -> laravel::Result<RunResource> {
    Ok((&Run::query().with(Run::created_by).find_or_fail(id).await?).into())
}
