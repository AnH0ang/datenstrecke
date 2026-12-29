use laravel::db;

use super::fill::clear;
use crate::models::{MergeRequest, Pointer, Project};

/// Deletes a project with its runs, its repository, its data and its snapshots.
pub async fn delete(project: Project) -> laravel::Result<()> {
    db::transaction(async |_| {
        // These hold on to accounts and snapshots that go with the project.
        project.runs().delete().await?;
        Pointer::query()
            .filter(Pointer::project_id.eq(project.id))
            .delete()
            .await?;
        MergeRequest::query()
            .filter(MergeRequest::project_id.eq(project.id))
            .delete()
            .await?;

        project.clone().delete().await
    })
    .await?;

    // Whoever makes a project with the same name clears what is left here.
    if let Err(error) = clear(&project).await {
        tracing::error!(project = project.slug, "files of a deleted project are left: {error}");
    }

    tracing::info!(project = project.slug, "project deleted");

    Ok(())
}
