use laravel::db;
use laravel::model::create;

use crate::access::environment_of;
use crate::jobs::SetModelAlias;
use crate::models::{AuditEntry, Pointer, Project, Snapshot, SnapshotKind, User};

/// Makes a snapshot the current one of its dataset.
pub async fn point(project: &Project, environment: &str, snapshot: &Snapshot, actor: &User) -> laravel::Result<()> {
    let place =
        Pointer::project_id.eq(project.id) & Pointer::environment.eq(environment) & Pointer::node.eq(&snapshot.node);

    if Pointer::query()
        .filter(place.clone() & Pointer::snapshot_id.eq(snapshot.id))
        .exists()
        .await?
    {
        return Ok(());
    }

    let pointer = create!(Pointer {
        project_id: project.id,
        environment,
        node: &snapshot.node,
        fingerprint: &snapshot.fingerprint,
        snapshot_id: snapshot.id,
        moved_by_id: Some(actor.id),
    });
    Pointer::update_or_create(place, pointer).await?;
    let target = format!("{}@{}", snapshot.node, snapshot.fingerprint);
    AuditEntry::note(actor, "pointers.move", &project.slug, environment, &target).await?;

    if snapshot.kind == SnapshotKind::Model {
        // The pointer here is the truth. If MLflow is away, the alias catches up with the next move.
        SetModelAlias {
            project: project.slug.clone(),
            model: snapshot.node.clone(),
            environment: environment.to_owned(),
            version: snapshot.version.clone(),
        }
        .dispatch()
        .await?;
    }

    Ok(())
}

/// A new environment starts with what its origin points at. No data is copied.
pub async fn copy(project: &Project, branch: &str, environment: &str) -> laravel::Result<()> {
    let source = environment_of(branch);

    db::query!(
        "INSERT INTO pointers (id, project_id, environment, node, fingerprint, snapshot_id, created_at, updated_at)
         SELECT uuidv7(), project_id, {environment}, node, fingerprint, snapshot_id, now(), now()
         FROM pointers WHERE project_id = {project.id} AND environment = {source}
         ON CONFLICT (project_id, environment, node) DO UPDATE
         SET fingerprint = excluded.fingerprint, snapshot_id = excluded.snapshot_id, updated_at = excluded.updated_at"
    )
    .insert()
    .await?;

    Ok(())
}
