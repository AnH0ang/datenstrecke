use laravel::prelude::*;

use crate::access::Scope;
use crate::http::handlers::{audit, instance, members, roles, scopes, service_accounts, service_tokens, tokens};
use crate::http::middleware::{Audited, audit as audited, can};

/// Who may do what, on the instance and in a project.
pub fn routes(route: &mut Router) {
    route.get("/tokens", tokens::index);
    route.post("/tokens", tokens::store);
    route.delete("/tokens/{token}", tokens::destroy);

    route.get("/roles", roles::index);
    route.middleware(can(Scope::RoleWrite)).group(|route| {
        route.post("/roles", roles::store);
        route.put("/roles/{role}", roles::update);
        route.delete("/roles/{role}", roles::destroy);
    });

    route
        .prefix("/instance")
        .middleware(can(Scope::InstanceAdmin))
        .group(|route| {
            route.get("/audit", instance::audit::index);
            route.get("/members", instance::members::index);
            route.post("/members", instance::members::store);
            route.delete("/members/{binding}", instance::members::destroy);
        });

    route.prefix("/projects/{project}").group(|route| {
        route.get("/scopes", scopes::index);
        route
            .get("/principals/{principal}/scopes", scopes::of_principal)
            .middleware(can(Scope::MemberRead));

        route.get("/members", members::index).middleware(can(Scope::MemberRead));
        route
            .post("/members", members::store)
            .middleware(can(Scope::MemberWrite));
        route
            .delete("/members/{binding}", members::destroy)
            .middleware(can(Scope::MemberWrite));

        route
            .get("/service-accounts", service_accounts::index)
            .middleware(can(Scope::MemberRead));
        route.middleware(can(Scope::TokenWrite)).group(|route| {
            route.post("/service-accounts", service_accounts::store);
            route.delete("/service-accounts/{account}", service_accounts::destroy);
            route.post("/service-accounts/{account}/tokens", service_tokens::store);
            route.delete("/tokens/{token}", service_tokens::destroy);
        });

        route.get("/audit", audit::index).middleware(can(Scope::AuditRead));
        // Who has taken the log away is in the log.
        route
            .get("/audit/export", audit::export)
            .middleware((audited(Audited::Always), can(Scope::AuditRead)));
    });
}
