use laravel::http::Created;
use laravel::prelude::*;
use serde::Serialize;

use super::graph::Reference;
use crate::access::Scope;
use crate::actions::commits::{self, Committed, Edit};
use crate::http::middleware::Caller;
use crate::models::Project;
use crate::services::git::{Changes, Commit, Repository};
use crate::services::{blocking, engine};
use crate::support::Problem;

/// How many commits a page of the history shows.
const SHOWN: usize = 50;

#[derive(Serialize)]
pub struct History {
    commits: Vec<Commit>,
}

/// The last commits up to a branch or commit, the newest first.
pub async fn index(project: Project, Query(reference): Query<Reference>) -> laravel::Result<Json<History>> {
    let commits = blocking(move || Repository::open(&project.slug)?.history(&reference.name(), SHOWN)).await?;

    Ok(Json(History { commits }))
}

#[laravel::input]
#[validate(authenticated)]
pub struct StoreCommit {
    #[validate(required)]
    branch: String,
    #[serde(default)]
    #[validate(max_length(2000))]
    message: String,
    #[validate(required)]
    files: Vec<StoreFile>,
}

#[laravel::input]
pub struct StoreFile {
    #[validate(required, max_length(300))]
    path: String,
    /// The whole new text. `null` deletes the file.
    content: Option<String>,
    /// The hash of the version that the edit started from. A new file has none.
    base_hash: Option<String>,
}

/// Validates one or more files and commits them. Each file carries the hash it was based on.
pub async fn store(
    project: Project,
    caller: Caller,
    Valid(input): Valid<StoreCommit>,
) -> laravel::Result<Created<Committed>> {
    // The path says whether a file is code as a whole.
    for file in &input.files {
        let scope = if engine::is_code(&file.path) {
            Scope::CodeWrite
        } else {
            Scope::FlowWrite
        };
        caller.require(scope, &project.slug, "")?;
    }

    // A flow can hold code as well.
    let texts = input
        .files
        .iter()
        .map(|file| (file.path.clone(), file.content.clone()))
        .collect();
    code_allowed(&caller, &project, vec![input.branch.clone()], texts).await?;
    let edits = input
        .files
        .into_iter()
        .map(|file| Edit {
            path: file.path,
            content: file.content,
            base_hash: file.base_hash,
        })
        .collect();

    Ok(Created(
        commits::create(&project, input.branch, &input.message, edits, &caller.user).await?,
    ))
}

/// Refuses files with code that none of the branches or commits has, unless the caller may write code.
pub(super) async fn code_allowed(
    caller: &Caller,
    project: &Project,
    references: Vec<String>,
    files: Changes,
) -> laravel::Result<()> {
    if caller.grants.allow(Scope::CodeWrite, &project.slug, "") {
        return Ok(());
    }

    let slug = project.slug.clone();
    let brings_code = blocking(move || {
        let references: Vec<_> = references.iter().map(String::as_str).collect();

        engine::brings_code(&slug, &references, &files)
    });

    if brings_code.await? {
        return Err(Problem::forbidden(format!("Missing scope {}", Scope::CodeWrite)).into());
    }

    Ok(())
}
