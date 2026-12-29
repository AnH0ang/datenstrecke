use laravel::prelude::*;

use crate::access::Scope;
use crate::http::handlers::{channels, connections};
use crate::http::middleware::can;

/// What a project reads from and writes to, and where its messages go.
pub fn routes(route: &mut Router) {
    route.prefix("/projects/{project}").group(|route| {
        route.middleware(can(Scope::ConnectionRead)).group(|route| {
            route.get("/connections", connections::index);
            route.get("/channels", channels::index);
        });
        route
            .get("/connections/{name}/browse", connections::browse)
            .middleware(can(Scope::ConnectionUse));

        route.middleware(can(Scope::ConnectionWrite)).group(|route| {
            route.put("/connections/{name}", connections::update);
            route.delete("/connections/{name}", connections::destroy);
            route.post("/connections/{name}/test", connections::test);

            route.put("/channels/{name}", channels::update);
            route.delete("/channels/{name}", channels::destroy);
            route.post("/channels/{name}/test", channels::test);
        });
    });
}
