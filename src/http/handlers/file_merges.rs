use laravel::prelude::*;
use serde::Serialize;

use crate::models::Project;
use crate::services::blocking;
use crate::services::git::Repository;

#[laravel::input]
#[validate(authenticated)]
pub struct StoreFileMerge {
    #[validate(required)]
    branch: String,
    #[validate(required)]
    path: String,
    /// The hash of the version that the edit started from.
    base_hash: Option<String>,
    content: String,
}

#[derive(Serialize)]
pub struct MergedFile {
    content: String,
    /// Whether both sides changed the same lines, which are then marked in the text.
    conflict: bool,
    /// The hash of the version on the branch, on which the merged text is based.
    base_hash: String,
}

/// Merges an edit that was based on an older version with the version on the branch. Nothing is saved.
pub async fn store(project: Project, Valid(input): Valid<StoreFileMerge>) -> laravel::Result<Json<MergedFile>> {
    let merged = blocking(move || {
        let repository = Repository::open(&project.slug)?;
        let (current, hash) = repository.text(&input.branch, &input.path)?;
        let (content, conflict) =
            repository.merge_texts(input.base_hash.as_deref(), &input.content, &current, &input.path)?;

        Ok(MergedFile {
            content,
            conflict,
            base_hash: hash,
        })
    });

    Ok(Json(merged.await?))
}
