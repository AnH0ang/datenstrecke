use laravel::db;
use laravel::model::update;

use crate::models::{MergeRequest, MergeRequestStatus, Pointer, Project};
use crate::services::blocking;
use crate::services::git::{MAIN, Repository};
use crate::support::Problem;

/// Deletes a branch with its environment, and closes its merge request.
pub async fn delete(project: &Project, name: &str) -> laravel::Result<()> {
    if name == MAIN {
        return Err(Problem::new("protected_branch", "main cannot be deleted").into());
    }

    db::transaction(async |_| {
        Pointer::query()
            .filter(Pointer::project_id.eq(project.id) & Pointer::environment.eq(name))
            .delete()
            .await?;
        update!(MergeRequest::open_for(project, name) {
            status: MergeRequestStatus::Closed
        })
        .await?;

        // The branch goes last. If that fails, the rows come back.
        let (slug, branch) = (project.slug.clone(), name.to_owned());
        blocking(move || Repository::open(&slug)?.delete_branch(&branch)).await
    })
    .await
}
