use datenstrecke_engine::flow::Holds;
use datenstrecke_engine::python::{Hint, StepFunction, StepParam};
use indexmap::IndexMap;
use laravel::prelude::*;
use serde::Serialize;

use super::graph::Reference;
use crate::models::Project;
use crate::services::git::Repository;
use crate::services::{blocking, engine};

#[derive(Serialize)]
pub struct Steps {
    steps: Vec<Step>,
}

#[derive(Serialize)]
struct Step {
    function: String,
    file: String,
    line: usize,
    description: String,
    /// Argument to what it takes.
    inputs: IndexMap<String, Hint>,
    params: Vec<StepParam>,
    /// Output port to the kind that it gives.
    ports: IndexMap<String, Holds>,
    /// Whether it fits an estimator for a `train_python` transform, and is no python step.
    trains: bool,
    /// Whether it measures a model, as the metric of a transform, and is no python step.
    measures: bool,
}

/// The Python functions that a transform can run, read from their source text.
pub async fn index(project: Project, Query(reference): Query<Reference>) -> laravel::Result<Json<Steps>> {
    let definition = blocking(move || {
        let commit = Repository::open(&project.slug)?.commit_id(&reference.name())?;

        engine::project(&project.slug, &commit)
    })
    .await?;

    Ok(Json(Steps {
        steps: definition.functions().values().map(Into::into).collect(),
    }))
}

impl From<&StepFunction> for Step {
    fn from(found: &StepFunction) -> Self {
        Self {
            function: found.function.clone(),
            file: found.file.clone(),
            line: found.line,
            description: found.description.clone(),
            inputs: found.inputs.clone(),
            params: found.params.clone(),
            ports: found.ports(),
            trains: found.trains(),
            measures: found.measures(),
        }
    }
}
