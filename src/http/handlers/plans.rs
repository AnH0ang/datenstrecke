use std::collections::HashMap;

use laravel::prelude::*;
use laravel::time::civil::Date;
use serde_json::{Map, Value, json};

use crate::http::middleware::Environment;
use crate::models::Project;
use crate::services::engine::{self, Question, Situation};

#[laravel::query]
pub struct At {
    /// A branch or a commit. That of the environment without it.
    #[default]
    r#ref: String,
}

#[laravel::input]
#[validate(authenticated)]
pub struct Wanted {
    #[serde(default)]
    targets: Vec<String>,
    #[serde(default)]
    force: bool,
    #[serde(default)]
    params: Map<String, Value>,
    run_date: Option<Date>,
}

/// Plans a build without running it, and says how long each step usually takes.
pub async fn store(
    project: Project,
    Environment(environment): Environment,
    Query(At { r#ref }): Query<At>,
    Valid(wanted): Valid<Wanted>,
) -> laravel::Result<Json<Value>> {
    let commit = project
        .commit_at(if r#ref.is_empty() { None } else { Some(&r#ref) }, &environment)
        .await?;
    let situation = project.situation_at(&environment, commit).await?;
    let situation = Situation {
        params: wanted.params.into_iter().collect(),
        run_date: wanted.run_date.map_or(situation.run_date, |date| date.to_string()),
        ..situation
    };
    let question = Question::Plan {
        targets: wanted.targets,
        force: wanted.force,
    };
    let mut plan = engine::answer(situation, question).await?.value;
    let steps = plan["steps"].as_array_mut().map(std::mem::take).unwrap_or_default();
    let nodes: Vec<_> = steps
        .iter()
        .filter_map(|step| Some(step["node"].as_str()?.to_owned()))
        .collect();
    let usual = project.usual_durations(&nodes).await?;

    Ok(Json(json!({
        "environment": plan["environment"],
        "run_date": plan["run_date"],
        "params": plan["params"],
        "targets": plan["targets"],
        "steps": steps.iter().map(|step| shown(step, &usual)).collect::<Vec<_>>(),
    })))
}

fn shown(step: &Value, usual: &HashMap<String, f64>) -> Value {
    let named = [
        "node",
        "type",
        "outputs",
        "action",
        "reason",
        "fingerprint",
        "needs",
        "settled",
        "pool",
    ];
    let mut shown: Map<_, _> = named
        .into_iter()
        .map(|name| (name.to_owned(), step[name].clone()))
        .collect();
    let usual = step["node"].as_str().and_then(|node| usual.get(node));
    shown.insert("usual_duration".to_owned(), json!(usual));

    Value::Object(shown)
}
