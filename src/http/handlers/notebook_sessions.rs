use laravel::http::Created;
use laravel::prelude::*;
use laravel::str::Uuid;

use crate::actions::notebooks;
use crate::http::middleware::{Caller, Environment};
use crate::http::resources::NotebookSessionResource;
use crate::models::{NotebookSession, Project};

#[laravel::input]
#[validate(authenticated)]
pub struct Open {
    #[validate(required, max_length(300))]
    path: String,
}

/// Opens a notebook in an editor. If the caller has an open session for it, that one is returned.
pub async fn store(
    project: Project,
    caller: Caller,
    Environment(environment): Environment,
    Valid(input): Valid<Open>,
) -> laravel::Result<Created<NotebookSessionResource>> {
    let session = notebooks::start(&project, &environment, &input.path, &caller.user).await?;
    let session = find(&project, &caller, &environment, session.id).await?;

    Ok(Created((&session).into()))
}

/// The state of a session of the caller, which says when the editor is ready.
pub async fn show(
    project: Project,
    Params((_, id)): Params<(String, Uuid)>,
    caller: Caller,
    Environment(environment): Environment,
) -> laravel::Result<Json<NotebookSessionResource>> {
    Ok(Json((&find(&project, &caller, &environment, id).await?).into()))
}

/// Stops a session of the caller.
///
/// The notebooks that were changed in it are then committed, unless the branch is `main` or the caller may not write
/// code. The answer comes before that.
pub async fn destroy(
    project: Project,
    Params((_, id)): Params<(String, Uuid)>,
    caller: Caller,
    Environment(environment): Environment,
) -> laravel::Result<Json<NotebookSessionResource>> {
    let mut session = find(&project, &caller, &environment, id).await?;
    notebooks::stop(&mut session).await?;

    Ok(Json((&session).into()))
}

/// Nobody sees the sessions of others.
async fn find(project: &Project, caller: &Caller, environment: &str, id: Uuid) -> laravel::Result<NotebookSession> {
    project
        .notebook_sessions()
        .filter(NotebookSession::id.eq(id) & NotebookSession::environment.eq(environment))
        .filter(NotebookSession::owner_id.eq(caller.user.id))
        .with(NotebookSession::owner)
        .first_or_fail()
        .await
}
