use laravel::prelude::*;

use crate::access::Scope;
use crate::http::handlers::{notebook_sessions, notebooks};
use crate::http::middleware::can;

/// Notebooks, and the editors in which people have them open.
pub fn routes(route: &mut Router) {
    route.prefix("/projects/{project}").group(|route| {
        route
            .get("/notebooks", notebooks::index)
            .middleware(can(Scope::FlowRead));
        route
            .post("/notebooks", notebooks::store)
            .middleware(can(Scope::CodeWrite));

        route.middleware(can(Scope::NotebookRun)).group(|route| {
            route.post("/notebook-sessions", notebook_sessions::store);
            route.get("/notebook-sessions/{session}", notebook_sessions::show);
            route.delete("/notebook-sessions/{session}", notebook_sessions::destroy);
        });
    });
}
