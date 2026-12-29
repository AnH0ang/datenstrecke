use laravel::auth::Authenticate;
use laravel::http::{Next, middleware};
use laravel::prelude::*;

use super::auditing::Needed;
use crate::access::{Grants, Scope};
use crate::http::ProjectTokens;
use crate::models::User;
use crate::support::Problem;

/// Who asks, and what they may do. Handlers take it for decisions that depend on what is asked.
#[derive(Clone)]
pub struct Caller {
    pub user: User,
    pub grants: Grants,
}

/// The environment that a request names with `?env=`, and for which its scope was checked.
#[derive(Clone, Debug)]
pub struct Environment(pub String);

/// Finds out who asks. A token goes before a session and needs none, so it needs no protection against forgery either.
#[middleware]
pub async fn identified(request: Request, next: Next) -> laravel::Result<Response> {
    if request.bearer_token().is_some() {
        return Authenticate::via::<ProjectTokens>().handle(request, next).await;
    }

    Ok(next.run(request).await)
}

/// Lets only signed-in callers through. What they see is then up to the handler.
#[middleware]
pub async fn signed_in(mut request: Request, next: Next) -> laravel::Result<Response> {
    let caller = Caller::of(&request).await?.or_abort(401)?;
    request.extensions_mut().insert(caller);

    Ok(next.run(request).await)
}

/// Lets only callers through who hold a scope, in the project and the environment that the address names.
#[middleware]
pub async fn can(mut request: Request, next: Next, scope: Scope) -> laravel::Result<Response> {
    let environment = request.query::<InEnvironment>().await?.env;

    if scope.is_per_environment() && environment.is_none() {
        laravel::validation::invalid!(env => "Name the environment");
    }

    asks_for(&request, scope);
    let environment = environment.unwrap_or_default();
    let project = request.route("project").unwrap_or_default().to_owned();
    let caller = request.extension::<Caller>().or_abort(401)?;

    if !caller.grants.allow(scope, &project, &environment) {
        return Err(Problem::forbidden(format!("Missing scope {scope}")).into());
    }

    request.extensions_mut().insert(Environment(environment));

    Ok(next.run(request).await)
}

/// Lets only callers through who hold one of these scopes. Which of them a request needs depends on its body, so the
/// handler has the last word. None of them may depend on the environment.
#[middleware]
pub async fn can_any(request: Request, next: Next, scopes: &'static [Scope]) -> laravel::Result<Response> {
    let project = request.route("project").unwrap_or_default();
    let caller = request.extension::<Caller>().or_abort(401)?;

    let held = scopes.iter().find(|scope| caller.grants.allow(**scope, project, ""));

    if let Some(scope) = held.or(scopes.first()) {
        asks_for(&request, *scope);
    }

    if held.is_none() {
        let missing = scopes.first().map(ToString::to_string).unwrap_or_default();

        return Err(Problem::forbidden(format!("Missing scope {missing}")).into());
    }

    Ok(next.run(request).await)
}

/// Tells the audit log which scope a request needs, whether or not the caller holds it.
fn asks_for(request: &Request, scope: Scope) {
    if let Some(needed) = request.extension::<Needed>() {
        needed.add(scope);
    }
}

#[laravel::query]
struct InEnvironment {
    env: Option<String>,
}

impl Caller {
    /// Whoever signed in, or came with a token. An account that is switched off is nobody.
    pub async fn of(request: &Request) -> laravel::Result<Option<Self>> {
        let Some(user) = request.user::<User>().await?.filter(|user| user.active) else {
            return Ok(None);
        };
        let grants = match request.extension::<Grants>() {
            Some(grants) => grants.clone(),
            None => Grants::of(&user).await?,
        };

        Ok(Some(Self { user, grants }))
    }

    /// For a scope that depends on what the body of a request holds.
    pub fn require(&self, scope: Scope, project: &str, environment: &str) -> laravel::Result<()> {
        if self.grants.allow(scope, project, environment) {
            return Ok(());
        }

        Err(Problem::forbidden(format!("Missing scope {scope}")).into())
    }
}
