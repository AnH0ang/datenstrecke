use laravel::prelude::*;

use crate::access::Scope;
use crate::http::handlers::{inbox, instance, pools, schemas};
use crate::http::middleware::can;

/// What is the same for everybody.
pub fn public(route: &mut Router) {
    route.get("/schema/flow.json", schemas::flow);
    route.get("/schema/manifest.json", schemas::manifest);
    route.get("/schema/connection.json", schemas::connection);
    route.get("/schema/check.json", schemas::check);
}

pub fn routes(route: &mut Router) {
    route.get("/inbox", inbox::index);
    route
        .get("/instance/system", instance::system::show)
        .middleware(can(Scope::InstanceAdmin));

    route.get("/pools", pools::index);
    route
        .put("/pools/{pool}", pools::update)
        .middleware(can(Scope::PoolWrite));
    route
        .delete("/pools/{pool}", pools::destroy)
        .middleware(can(Scope::PoolWrite));
}
