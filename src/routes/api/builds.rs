use laravel::prelude::*;

use crate::access::Scope;
use crate::http::handlers::{approvals, logs, plans, runs, triggers};
use crate::http::middleware::{Audited, audit, can};

/// Runs, and what starts them.
pub fn routes(route: &mut Router) {
    route.prefix("/projects/{project}").group(|route| {
        route.get("/runs", runs::index).middleware(can(Scope::RunRead));
        // A build reads and writes with the credentials of the project's connections.
        route
            .post("/runs", runs::store)
            .middleware((can(Scope::FlowRun), can(Scope::ConnectionUse)));
        route.get("/runs/{run}", runs::show).middleware(can(Scope::RunRead));
        route
            .post("/runs/{run}/cancel", runs::cancel)
            .middleware(can(Scope::RunCancel));
        route
            .get("/runs/{run}/logs", logs::index)
            .middleware(can(Scope::RunRead));
        route
            .put("/runs/{run}/approvals/{node}", approvals::update)
            .middleware(can(Scope::RunApprove));

        // A question that needs a body changes nothing.
        route
            .post("/plans", plans::store)
            .without_middleware::<audit>()
            .middleware((audit(Audited::Never), can(Scope::RunRead)));

        route.get("/triggers", triggers::index).middleware(can(Scope::FlowRead));
        route
            .patch("/triggers/{name}", triggers::update)
            .middleware(can(Scope::TriggerWrite));
        route
            .post("/triggers/{name}/runs", triggers::run)
            .middleware(can(Scope::FlowRun));
    });
}
