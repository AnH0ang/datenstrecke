use laravel::db;
use laravel::prelude::*;
use laravel::str::Uuid;

use crate::models::{Project, Snapshot};
use crate::services::{blocking, engine};
use crate::support::Problem;

/// Deletes the snapshots that no pointer, no active run and no rule of the project needs. Returns how many.
pub async fn collect(project: &Project) -> laravel::Result<usize> {
    let border = laravel::now().minus(project.keep_days.days()).timestamp();
    let old = db::query!(
        "WITH ranked AS (
            SELECT id, node, fingerprint, built_at,
                row_number() OVER (PARTITION BY node, environment ORDER BY built_at DESC) AS place
            FROM snapshots WHERE project_id = {project.id}
        ), kept AS (
            SELECT snapshot_id AS id FROM pointers WHERE project_id = {project.id}
        )
        SELECT id, node, fingerprint FROM ranked
        WHERE place > {project.keep_snapshots} AND built_at <= {border} AND id NOT IN (SELECT id FROM kept)
            AND NOT EXISTS (
                SELECT 1 FROM run_steps JOIN runs ON runs.id = run_steps.run_id
                WHERE run_steps.project_id = {project.id} AND runs.status IN ('queued', 'running')
                    AND run_steps.fingerprint = ranked.fingerprint AND run_steps.outputs @> to_jsonb(ranked.node)
            )
            -- A current model reads its training data again to look for drift.
            AND NOT EXISTS (
                SELECT 1 FROM snapshots AS models
                WHERE models.id IN (SELECT id FROM kept) AND models.kind = 'model'
                    AND models.inputs ->> ranked.node = ranked.fingerprint
            )"
    )
    .select_as::<(Uuid, String, String)>()
    .await?;

    for (id, node, fingerprint) in &old {
        // The row goes first. A folder without a row is only wasted space, and a row without its folder an error.
        Snapshot::query().filter(Snapshot::id.eq(*id)).delete().await?;
        let (shelf, node, fingerprint) = (engine::Shelf::from(project), node.clone(), fingerprint.clone());
        blocking(move || {
            Ok(engine::store(&shelf)?
                .delete(&node, &fingerprint)
                .map_err(Problem::from)?)
        })
        .await?;
    }

    if !old.is_empty() {
        // Every process forgets now what it remembers of them.
        Project::query()
            .filter(Project::id.eq(project.id))
            .increment(Project::cleanups, 1)
            .await?;
        tracing::info!(project = project.slug, deleted = old.len(), "snapshots deleted");
    }

    Ok(old.len())
}
