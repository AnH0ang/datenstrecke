use laravel::prelude::*;
use laravel::str::Uuid;
use serde::Serialize;

use crate::access::{Grants, PROD, Scope};
use crate::http::middleware::Caller;
use crate::models::User;

/// What somebody may do in `prod`, and in the environment of every branch.
#[derive(Serialize)]
pub struct Scopes {
    prod: Vec<Scope>,
    dev: Vec<Scope>,
}

impl Scopes {
    fn of(grants: &Grants, project: &str) -> Self {
        Self {
            prod: grants.effective(project, PROD),
            dev: grants.effective(project, "dev"),
        }
    }
}

/// What the caller may do in a project. The Studio disables the rest and names the missing scope.
///
/// Whoever has no role gets empty lists, whether there is such a project or not.
pub async fn index(caller: Caller, Params(project): Params<String>) -> Json<Scopes> {
    Json(Scopes::of(&caller.grants, &project))
}

/// What a person or a service account may do in a project.
pub async fn of_principal(Params((project, principal)): Params<(String, Uuid)>) -> laravel::Result<Json<Scopes>> {
    let user = User::find_or_fail(principal).await?;

    Ok(Json(Scopes::of(&Grants::of(&user).await?, &project)))
}
