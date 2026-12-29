use laravel::prelude::*;
use serde::Serialize;

use super::graph::Reference;
use crate::models::Project;
use crate::services::blocking;
use crate::services::git::{File, Repository};

#[derive(Serialize)]
pub struct Files {
    commit: String,
    files: Vec<File>,
}

/// The path, hash and size of every file of a branch or commit, without the text.
pub async fn index(project: Project, Query(reference): Query<Reference>) -> laravel::Result<Json<Files>> {
    let found = blocking(move || {
        let repository = Repository::open(&project.slug)?;
        let commit = repository.commit_id(&reference.name())?;

        Ok(Files {
            files: repository.files(&commit)?,
            commit,
        })
    });

    Ok(Json(found.await?))
}

#[derive(Serialize)]
pub struct Text {
    pub path: String,
    pub hash: String,
    pub content: String,
}

/// The text of one file of a branch or commit, with the hash that a commit of an edit has to carry.
pub async fn show(
    project: Project,
    Params((_, path)): Params<(String, String)>,
    Query(reference): Query<Reference>,
) -> laravel::Result<Json<Text>> {
    let found = blocking(move || {
        let (content, hash) = Repository::open(&project.slug)?.text(&reference.name(), &path)?;

        Ok(Text { path, hash, content })
    });

    Ok(Json(found.await?))
}
