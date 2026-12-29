//! What the proxy asks before it passes a request on to another program.

use http::HeaderMap;
use laravel::prelude::*;
use serde::Serialize;

use crate::access::Scope;
use crate::http::middleware::Caller;
use crate::models::NotebookSession;
use crate::support::Problem;

#[derive(Serialize)]
pub struct Gate {
    allowed: bool,
}

/// The pages of `MLflow` show the experiments of every project, so the scope has to be held on the instance.
pub async fn mlflow(caller: Caller) -> laravel::Result<Json<Gate>> {
    caller.require(Scope::ModelRead, "", "")?;

    Ok(Json(Gate { allowed: true }))
}

/// The header `X-Upstream` of the answer names the server that has the notebook session.
pub async fn notebook(caller: Caller, headers: HeaderMap) -> laravel::Result<Response> {
    let uri = headers.get("x-forwarded-uri").and_then(|uri| uri.to_str().ok());
    let session = NotebookSession::behind(uri.unwrap_or_default(), &caller.user)
        .await?
        // Somebody can lose the right to it while it runs.
        .filter(|session| {
            caller
                .grants
                .allow(Scope::NotebookRun, &session.project.slug, &session.environment)
        })
        .ok_or_else(|| Problem::forbidden("Only the owner of a running session can open it"))?;

    Ok(Json(Gate { allowed: true }).with_header("x-upstream", session.address))
}
