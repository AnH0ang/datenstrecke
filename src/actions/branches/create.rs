use crate::actions::snapshots;
use crate::models::Project;
use crate::services::blocking;
use crate::services::git::Repository;

/// Creates a branch, and returns the commit that it starts at. Its environment starts with the snapshots of the one
/// that it comes from.
pub async fn create(project: &Project, name: &str, start: &str) -> laravel::Result<String> {
    let (slug, branch, origin) = (project.slug.clone(), name.to_owned(), start.to_owned());
    let commit = blocking(move || Repository::open(&slug)?.create_branch(&branch, &origin)).await?;

    if let Err(error) = snapshots::copy(project, start, name).await {
        let (slug, branch) = (project.slug.clone(), name.to_owned());
        blocking(move || Repository::open(&slug)?.delete_branch(&branch)).await?;

        return Err(error);
    }

    Ok(commit)
}
