use std::sync::{Arc, Mutex};

use laravel::http::{Next, middleware};
use laravel::model::create;
use laravel::prelude::*;
use laravel::routing::CurrentRoute;

use super::{Caller, Environment};
use crate::access::Scope;
use crate::models::{AuditEntry, Outcome, User};

/// Which requests leave an entry in the audit log.
#[derive(Clone, Copy, PartialEq, Eq)]
pub enum Audited {
    /// Everything that can change something.
    Writes,
    /// Also what is only read, such as a download.
    Always,
    /// Nothing, for a question that needs a body.
    Never,
}

/// What a request was about besides its address, such as the datasets of a query. A handler adds it to its response.
#[derive(Clone)]
pub struct Subject(pub String);

/// The scopes that were asked for on the way to the handler.
#[derive(Clone, Default)]
pub(super) struct Needed(Arc<Mutex<Vec<String>>>);

impl Needed {
    pub fn add(&self, scope: Scope) {
        if let Ok(mut scopes) = self.0.lock() {
            scopes.push(scope.to_string());
        }
    }

    fn listed(&self) -> String {
        self.0.lock().map(|scopes| scopes.join(", ")).unwrap_or_default()
    }
}

/// Writes down who did what, and also what was refused or has failed.
#[middleware]
pub async fn audit(mut request: Request, next: Next, audited: Audited) -> laravel::Result<Response> {
    let reads = request.method().is_safe();

    if audited == Audited::Never || (reads && audited == Audited::Writes) {
        return Ok(next.run(request).await);
    }

    let entry = Entry::of(&request);
    let needed = Needed::default();
    request.extensions_mut().insert(needed.clone());
    let response = next.run(request).await;

    if let Some(entry) = entry {
        let subject = response.extensions().get::<Subject>().map(|subject| subject.0.clone());
        entry.record(outcome_of(&response), &needed.listed(), subject).await?;
    }

    Ok(response)
}

struct Entry {
    user: User,
    token: String,
    operation: String,
    project: String,
    environment: String,
    target: String,
    request_id: String,
}

impl Entry {
    fn of(request: &Request) -> Option<Self> {
        let caller = request.extension::<Caller>()?;
        let route = request.current_route()?;

        Some(Self {
            user: caller.user.clone(),
            token: caller
                .grants
                .token()
                .map(|token| token.name.clone())
                .unwrap_or_default(),
            operation: operation_of(route),
            project: request.route("project").unwrap_or_default().to_owned(),
            environment: request
                .extension::<Environment>()
                .map(|found| found.0.clone())
                .unwrap_or_default(),
            target: target_of(request, route),
            request_id: request.header("x-request-id").unwrap_or_default().to_owned(),
        })
    }

    async fn record(self, outcome: Outcome, scope: &str, subject: Option<String>) -> laravel::Result<()> {
        let target = [Some(self.target).filter(|target| !target.is_empty()), subject]
            .into_iter()
            .flatten()
            .collect::<Vec<_>>()
            .join("/");

        create!(AuditEntry {
            principal: self.user.principal(),
            token: self.token,
            operation: cut(&self.operation, 64),
            scope: cut(scope, 64),
            project: cut(&self.project, 64),
            environment: cut(&self.environment, 128),
            target: cut(&target, 300),
            outcome,
            request_id: cut(&self.request_id, 64),
        })
        .await?;

        Ok(())
    }
}

/// `runs.store` for `app::http::handlers::runs::store`.
fn operation_of(route: &CurrentRoute) -> String {
    let mut parts = route.handler().rsplit("::");
    let action = parts.next().unwrap_or_default();

    match parts.next() {
        Some(resource) => format!("{resource}.{action}"),
        None => action.to_owned(),
    }
}

/// The rest of the address: every parameter but the project.
fn target_of(request: &Request, route: &CurrentRoute) -> String {
    route
        .uri()
        .split('/')
        .filter_map(|segment| segment.strip_prefix('{')?.strip_suffix('}'))
        .map(|name| name.trim_start_matches('*').split(':').next().unwrap_or(name))
        .filter(|name| *name != "project")
        .filter_map(|name| request.route(name))
        .collect::<Vec<_>>()
        .join("/")
}

fn outcome_of(response: &Response) -> Outcome {
    match response.status() {
        StatusCode::UNAUTHORIZED | StatusCode::FORBIDDEN => Outcome::Denied,
        status if status.is_client_error() || status.is_server_error() => Outcome::Failed,
        _ => Outcome::Allowed,
    }
}

/// What a request names can be anything, and a long name must not fail the request.
fn cut(text: &str, length: usize) -> String {
    text.chars().take(length).collect()
}

impl AuditEntry {
    /// For what happens outside of a request, or as a part of one.
    pub async fn note(
        actor: &User,
        operation: &str,
        project: &str,
        environment: &str,
        target: &str,
    ) -> laravel::Result<()> {
        create!(AuditEntry {
            principal: actor.principal(),
            token: "",
            operation,
            scope: "",
            project: cut(project, 64),
            environment: cut(environment, 128),
            target: cut(target, 300),
            outcome: Outcome::Allowed,
            request_id: "",
        })
        .await?;

        Ok(())
    }
}

impl User {
    /// How the audit log calls an account. A service account has no address.
    pub fn principal(&self) -> String {
        cut(self.email.as_deref().unwrap_or(&self.name), 254)
    }
}
