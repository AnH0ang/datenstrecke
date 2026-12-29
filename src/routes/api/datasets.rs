use laravel::prelude::*;

use crate::access::Scope;
use crate::http::handlers::{
    charts, checks, code, current_models, exports, graph, nodes, previews, profiles, queries, relations, rows, steps,
    tests,
};
use crate::http::middleware::{Audited, audit, can};

/// What the flows say, and what is in the datasets.
pub fn routes(route: &mut Router) {
    route.prefix("/projects/{project}").group(|route| {
        route.get("/graph", graph::show).middleware(can(Scope::FlowRead));
        route.get("/steps", steps::index).middleware(can(Scope::FlowRead));
        route.post("/tests", tests::store).middleware(can(Scope::FlowRun));

        route.get("/nodes", nodes::index).middleware(can(Scope::DatasetRead));
        route
            .get("/nodes/{node}", nodes::show)
            .middleware(can(Scope::DatasetRead));
        // What Python needs to use a model. It is code that runs there, so reading alone is not enough.
        route
            .get("/models/{node}/current", current_models::show)
            .middleware((can(Scope::ModelRead), can(Scope::DatasetExport)));
        route
            .get("/models/{node}/sample", current_models::sample)
            .middleware((audit(Audited::Always), can(Scope::DatasetExport)));
        route
            .get("/nodes/{node}/data", exports::show)
            .middleware((audit(Audited::Always), can(Scope::DatasetExport)));
        route
            .get("/nodes/{node}/profile", profiles::show)
            .middleware(can(Scope::DatasetRead));
        route
            .get("/nodes/{node}/relations", relations::index)
            .middleware(can(Scope::DatasetRead));
        route.get("/checks", checks::index).middleware(can(Scope::DatasetRead));

        // Who has seen rows is written down, although nothing is changed.
        route
            .post("/nodes/{node}/rows", rows::index)
            .middleware(can(Scope::DatasetPreview));
        route
            .post("/previews", previews::store)
            .middleware(can(Scope::DatasetPreview));
        route
            .post("/profiles", profiles::store)
            .middleware(can(Scope::DatasetPreview));
        route
            .post("/queries", queries::store)
            .middleware(can(Scope::DatasetPreview));
        route
            .post("/charts", charts::store)
            .middleware(can(Scope::DatasetPreview));

        // Questions that need a body change nothing.
        route
            .without_middleware::<audit>()
            .middleware(audit(Audited::Never))
            .group(|route| {
                route.post("/checks", checks::store).middleware(can(Scope::DatasetRead));
                route.post("/code", code::show).middleware(can(Scope::FlowRead));
            });
    });
}
