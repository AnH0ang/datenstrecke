use laravel::prelude::*;
use serde_json::{Value, json};

use crate::config::Mlflow;
use crate::http::middleware::Environment;
use crate::models::{Project, Snapshot, SnapshotKind};
use crate::services::{blocking, engine};
use crate::support::Problem;

async fn current(project: &Project, environment: &str, node: &str) -> laravel::Result<Snapshot> {
    let found = project.current_snapshot(environment, node).await?;
    let snapshot = found.ok_or_else(|| {
        Problem::new(
            "no_snapshot",
            format!("{node} has no snapshot in {environment}. Build it first"),
        )
    })?;

    if snapshot.kind != SnapshotKind::Model {
        return Err(Problem::new("no_model", format!("{node} is not a model")).into());
    }

    Ok(snapshot)
}

/// What it takes to load the current version of a model in Python: the version itself, and where MLflow has it.
pub async fn show(
    project: Project,
    Params((_, node)): Params<(String, String)>,
    Environment(environment): Environment,
) -> laravel::Result<Json<Value>> {
    let manifest = current(&project, &environment, &node).await?.whole().await?;
    let config = laravel::config();
    let uri = &config.section::<Mlflow>().tracking_uri;

    Ok(Json(json!({
        "manifest": manifest.model,
        "metrics": manifest.metrics,
        "tracking": { "uri": uri, "workspace": project.slug, "artifacts": null },
    })))
}

/// Some of the rows that a model has learned from, as an Arrow stream. Empty when none were kept.
pub async fn sample(
    project: Project,
    Params((_, node)): Params<(String, String)>,
    Environment(environment): Environment,
) -> laravel::Result<Response> {
    let manifest = current(&project, &environment, &node).await?.whole().await?;
    let rows = blocking(move || {
        let sample = engine::store(&engine::Shelf::from(&project))?
            .sample(&manifest)
            .map_err(Problem::from)?;

        sample.map_or_else(|| Ok(Vec::new()), engine::arrow)
    })
    .await?;

    Ok(rows.with_header("content-type", "application/vnd.apache.arrow.stream"))
}
