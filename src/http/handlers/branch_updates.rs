use std::collections::BTreeMap;

use laravel::prelude::*;
use serde::Serialize;

use super::commits::code_allowed;
use crate::actions::branches;
use crate::http::middleware::Caller;
use crate::models::Project;
use crate::services::git::MAIN;

#[laravel::input]
#[validate(authenticated)]
pub struct StoreUpdate {
    #[validate(required)]
    branch: String,
    /// The whole text of each file that had a conflict, by path.
    #[serde(default)]
    resolutions: BTreeMap<String, String>,
}

#[derive(Serialize)]
pub struct Merged {
    pub commit: String,
}

/// Merges `main` into a branch, with the text of the files that had conflicts.
pub async fn store(
    project: Project,
    caller: Caller,
    Valid(input): Valid<StoreUpdate>,
) -> laravel::Result<Json<Merged>> {
    let texts = input
        .resolutions
        .iter()
        .map(|(path, text)| (path.clone(), Some(text.clone())))
        .collect();
    // What stands on one of the two sides is no new code.
    code_allowed(&caller, &project, vec![input.branch.clone(), MAIN.to_owned()], texts).await?;
    let commit = branches::update(&project, input.branch, input.resolutions, &caller.user).await?;

    Ok(Json(Merged { commit }))
}
