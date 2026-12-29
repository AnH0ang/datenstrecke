use std::sync::Arc;

use datenstrecke_engine::flow::Holds;
use datenstrecke_engine::store::Manifest;
use laravel::model::create;

use crate::models::{Project, Run, Snapshot, SnapshotKind, SnapshotManifest};
use crate::services::{blocking, engine};
use crate::support::Problem;

/// What a step left in the store.
pub async fn manifests(
    project: &Project,
    datasets: &[String],
    fingerprint: &str,
) -> laravel::Result<Vec<Arc<Manifest>>> {
    let (shelf, datasets, fingerprint) = (engine::Shelf::from(project), datasets.to_vec(), fingerprint.to_owned());

    blocking(move || {
        let store = engine::store(&shelf)?;
        let found = datasets
            .iter()
            .map(|dataset| store.manifest(dataset, &fingerprint))
            .collect::<Result<Vec<_>, _>>();

        Ok(found.map_err(Problem::from)?.into_iter().flatten().collect())
    })
    .await
}

/// Writes a snapshot into the database. One that is there already keeps where it was built first.
pub async fn record(run: &Run, manifest: &Manifest) -> laravel::Result<Snapshot> {
    let known = Snapshot::project_id.eq(run.project_id)
        & Snapshot::node.eq(&manifest.node)
        & Snapshot::fingerprint.eq(&manifest.fingerprint);
    let output = manifest.output.as_ref();
    let row = create!(Snapshot {
        project_id: run.project_id,
        node: &manifest.node,
        fingerprint: &manifest.fingerprint,
        kind: match manifest.kind {
            Holds::Table => SnapshotKind::Table,
            Holds::Model => SnapshotKind::Model,
            Holds::Evaluation => SnapshotKind::Evaluation,
        },
        rows: output.and_then(|output| i64::try_from(output.rows).ok()),
        size: output
            .and_then(|output| i64::try_from(output.size).ok())
            .unwrap_or_default(),
        duration: manifest.duration,
        commit: &run.commit,
        environment: &run.environment,
        run_id: Some(run.id),
        columns: output
            .map(|output| output
                .columns
                .iter()
                .map(|column| column.name.clone())
                .collect::<Vec<_>>())
            .unwrap_or_default(),
        metrics: manifest.metrics.clone(),
        minimized: minimized(manifest),
        inputs: manifest.parts.inputs.clone(),
        version: manifest
            .model
            .as_ref()
            .map(|model| model.version.clone())
            .unwrap_or_default(),
        built_at: manifest.created_at,
    });
    let snapshot = Snapshot::first_or_create(known, row).await?;
    let whole = create!(SnapshotManifest {
        snapshot_id: snapshot.id,
        manifest: serde_json::to_value(manifest)?
    });
    SnapshotManifest::update_or_create(SnapshotManifest::snapshot_id.eq(snapshot.id), whole).await?;

    Ok(snapshot)
}

/// Of an evaluation: the metrics of which less is better, if its report says so.
fn minimized(manifest: &Manifest) -> Option<Vec<String>> {
    serde_json::from_value(manifest.report.as_ref()?.get("minimized")?.clone()).ok()
}
