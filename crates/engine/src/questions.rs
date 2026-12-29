//! What a person asks about one version of a model. The engine finds the version and the rows, and Python the answer.

use std::sync::Arc;

use indexmap::IndexMap;
use jiff::Timestamp;
use polars::prelude::LazyFrame;
use serde_json::{Value, json};

use crate::Refusal;
use crate::plan;
use crate::python::{Errand, Kind};
use crate::store::Manifest;
use crate::transforms::{DATA, Frames, Trained};
use crate::workspace::Workspace;

/// Asks about a snapshot, which need not be the current one: a model, or the evaluation of one.
pub fn ask(workspace: &Workspace, node: &str, fingerprint: &str, question: &Value) -> Result<Value, Refusal> {
    let manifest = found(workspace, node, fingerprint)?;
    let (model, rows) = if manifest.model.is_some() {
        (trained(workspace, &manifest)?, None)
    } else {
        let (model, rows) = measured(workspace, &manifest)?;
        (model, Some(rows))
    };
    let answer = workspace.python.run(Errand {
        kind: Kind::Question,
        settings: question.clone(),
        tables: rows.into_iter().map(|rows| (DATA.to_owned(), rows)).collect::<Frames>(),
        models: IndexMap::from([("model".to_owned(), model)]),
        context: &workspace.context,
        tags: IndexMap::new(),
    })?;

    Ok(answer.value)
}

/// The training of a version of a model as the text of a marimo notebook.
pub fn notebook(workspace: &Workspace, node: &str, fingerprint: &str) -> Result<Value, Refusal> {
    let manifest = found(workspace, node, fingerprint)?;
    let model = manifest.model.as_ref().filter(|model| !model.recipe.is_null());
    let model = model.ok_or_else(|| {
        let message = format!("{node} comes from a python transform, or from a version before notebooks were written");
        Refusal::new(message).with_code("no_code")
    })?;
    let answer = workspace.python.run(Errand {
        kind: Kind::Notebook,
        settings: json!({ "name": node, "manifest": model }),
        tables: Frames::new(),
        models: IndexMap::new(),
        context: &workspace.context,
        tags: IndexMap::new(),
    })?;

    Ok(answer.value)
}

fn found(workspace: &Workspace, node: &str, fingerprint: &str) -> Result<Arc<Manifest>, Refusal> {
    workspace
        .store
        .manifest(node, fingerprint)?
        .ok_or_else(|| Refusal::new(format!("This version of {node} is not there any more")).with_code("not_built"))
}

fn trained(workspace: &Workspace, manifest: &Manifest) -> Result<Trained, Refusal> {
    let model = manifest
        .model
        .clone()
        .ok_or_else(|| Refusal::new(format!("{} is no model", manifest.node)))?;

    Ok(Trained {
        manifest: model,
        metrics: manifest.metrics.clone(),
        sample: workspace.store.sample(manifest)?,
    })
}

/// The very version and the very rows that an evaluation measured.
fn measured(workspace: &Workspace, evaluation: &Manifest) -> Result<(Trained, LazyFrame), Refusal> {
    let (mut model, mut rows) = (None, None);

    for (dataset, fingerprint) in &evaluation.parts.inputs {
        let found: Option<Arc<Manifest>> = workspace.store.manifest(dataset, fingerprint)?;

        match found {
            Some(found) if found.model.is_some() => model = Some(trained(workspace, &found)?),
            Some(found) if found.output.is_some() => rows = Some(workspace.store.scan(&found)?),
            _ if workspace.project.datasets().contains_key(dataset) => {
                let targets = std::slice::from_ref(dataset);
                let planned = plan::create(workspace, targets, false, Timestamp::now())?.fingerprints();

                // A dataset without a snapshot is computed again, as long as it would still be the same.
                if planned.get(dataset) == Some(fingerprint) {
                    rows = Some(workspace.under(planned).frame(dataset)?);
                }
            }
            _ => {}
        }
    }

    model.zip(rows).ok_or_else(|| {
        let message = "The rows of this evaluation are not there any more. Build it again to see them";
        Refusal::new(message).with_code("not_built")
    })
}
