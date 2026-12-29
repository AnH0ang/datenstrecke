use laravel::db;
use laravel::model::{create, update};

use crate::models::{MergeRequest, MergeRequestStatus, Project, User};
use crate::services::blocking;
use crate::services::git::{MAIN, Repository};
use crate::support::Problem;

/// Opens a merge request for a branch, or changes the open one, which keeps its author.
pub async fn request(
    project: &Project,
    branch: &str,
    title: &str,
    description: &str,
    actor: &User,
) -> laravel::Result<MergeRequest> {
    let (slug, name) = (project.slug.clone(), branch.to_owned());

    if branch == MAIN || !blocking(move || Ok(Repository::open(&slug)?.has_branch(&name))).await? {
        return Err(Problem::new("unknown_ref", format!("No branch {branch}")).into());
    }

    db::transaction(async |_| {
        if let Some(mut open) = MergeRequest::open_for(project, branch)
            .lock_for_update()
            .first()
            .await?
        {
            update!(open { title, description }).await?;

            return Ok(open);
        }

        create!(MergeRequest {
            project_id: project.id,
            branch,
            title,
            description,
            status: MergeRequestStatus::Open,
            author_id: actor.id,
        })
        .await
    })
    .await
}
