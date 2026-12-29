use std::collections::HashMap;

use indexmap::IndexMap;
use laravel::http::Created;
use laravel::model::update;
use laravel::prelude::*;
use laravel::str::Uuid;
use laravel::time::Timestamp;
use serde::Serialize;
use serde_json::Value;

use super::runs::shown;
use crate::access::PROD;
use crate::actions::triggers;
use crate::http::middleware::Caller;
use crate::http::resources::RunResource;
use crate::models::{Project, Run, RunStatus, Trigger};
use crate::support::Problem;

#[derive(Serialize)]
pub struct Triggers {
    triggers: Vec<Shown>,
}

#[derive(Serialize)]
struct Shown {
    name: String,
    cron: String,
    timezone: String,
    build: Vec<String>,
    params: IndexMap<String, String>,
    paused: bool,
    next_run_at: Option<Timestamp>,
    last_run: Option<LastRun>,
}

#[derive(Serialize)]
struct LastRun {
    id: Uuid,
    status: RunStatus,
    created_at: Timestamp,
    finished_at: Option<Timestamp>,
    trigger: String,
}

/// The triggers in the manifest on `main`, each with its last run and the time of the next one.
pub async fn index(project: Project) -> laravel::Result<Json<Triggers>> {
    let definition = project.definition(PROD).await?;
    let known = project.triggers().get().await?;
    let known: HashMap<_, _> = known.iter().map(|trigger| (trigger.name.as_str(), trigger)).collect();
    let mut shown = Vec::new();

    for (name, trigger) in definition.manifest.iter().flat_map(|manifest| &manifest.triggers) {
        let (state, last) = (known.get(name.as_str()), last_run(&project, name).await?);
        shown.push(Shown {
            name: name.clone(),
            cron: trigger.cron.clone(),
            timezone: trigger.timezone.clone(),
            build: trigger.build.clone(),
            params: trigger
                .params
                .iter()
                .map(|(name, value)| (name.clone(), text(value)))
                .collect(),
            paused: state.is_some_and(|state| state.paused),
            next_run_at: state.filter(|state| !state.paused).and_then(|state| state.next_run_at),
            last_run: last,
        });
    }

    Ok(Json(Triggers { triggers: shown }))
}

async fn last_run(project: &Project, trigger: &str) -> laravel::Result<Option<LastRun>> {
    let last = project
        .runs()
        .filter(Run::environment.eq(PROD) & Run::trigger.eq(trigger))
        .order_by(Run::id.desc())
        .first()
        .await?;

    Ok(last.map(|run| LastRun {
        id: run.id,
        status: run.status,
        created_at: run.created_at,
        finished_at: run.finished_at,
        trigger: run.trigger,
    }))
}

fn text(value: &Value) -> String {
    value.as_str().map_or_else(|| value.to_string(), str::to_owned)
}

#[laravel::input]
#[validate(authenticated)]
pub struct Pause {
    paused: bool,
}

#[derive(Serialize)]
pub struct Paused {
    name: String,
    paused: bool,
}

/// Pauses a trigger, or lets it go on. A paused trigger can still be started by hand.
pub async fn update(
    project: Project,
    Params((_, name)): Params<(String, String)>,
    Valid(input): Valid<Pause>,
) -> laravel::Result<Json<Paused>> {
    let definition = project.definition(PROD).await?;
    let written = definition
        .manifest
        .as_ref()
        .and_then(|manifest| manifest.triggers.get(&name));
    let trigger = project.triggers().filter(Trigger::name.eq(&name)).first().await?;
    let Some((written, mut trigger)) = written.zip(trigger) else {
        return Err(Problem::new("unknown_trigger", format!("No trigger {name} on main")).into());
    };
    // What was missed during a pause stays missed.
    update!(trigger {
        paused: input.paused,
        next_run_at: triggers::next_time(written)?
    })
    .await?;

    Ok(Json(Paused {
        name,
        paused: trigger.paused,
    }))
}

/// Starts what a trigger starts, now and as the caller.
pub async fn run(
    project: Project,
    Params((_, name)): Params<(String, String)>,
    caller: Caller,
) -> laravel::Result<Created<RunResource>> {
    let run = triggers::run(&project, &name, &caller.user).await?;

    Ok(Created(shown(run.id).await?))
}
