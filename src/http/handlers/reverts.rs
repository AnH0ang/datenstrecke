use laravel::prelude::*;

use super::branch_updates::Merged;
use super::commits::code_allowed;
use crate::access::Scope;
use crate::http::middleware::Caller;
use crate::models::Project;
use crate::services::git::{Author, MAIN, Repository};
use crate::services::{blocking, engine};
use crate::support::Problem;

#[laravel::input]
#[validate(authenticated)]
pub struct StoreRevert {
    #[validate(required)]
    branch: String,
    #[validate(required)]
    commit: String,
}

/// Undoes a commit with a new one on a branch other than `main`.
pub async fn store(
    project: Project,
    caller: Caller,
    Valid(input): Valid<StoreRevert>,
) -> laravel::Result<Json<Merged>> {
    // To take back code, or to bring back older code, is to write code.
    if !caller.grants.allow(Scope::CodeWrite, &project.slug, "") {
        let (slug, commit) = (project.slug.clone(), input.commit.clone());
        let undone = blocking(move || Repository::open(&slug)?.undone(&commit)).await?;

        if undone.keys().any(|path| engine::is_code(path)) {
            caller.require(Scope::CodeWrite, &project.slug, "")?;
        }

        code_allowed(&caller, &project, vec![input.commit.clone()], undone).await?;
    }

    if input.branch == MAIN {
        return Err(Problem::new("protected_branch", "main changes only through a publish").into());
    }

    let author = Author::from(&caller.user);
    let commit = blocking(move || Repository::open(&project.slug)?.revert(&input.branch, &input.commit, &author));

    Ok(Json(Merged { commit: commit.await? }))
}
