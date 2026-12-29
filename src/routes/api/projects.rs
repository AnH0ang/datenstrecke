use laravel::http::middleware::{LimitBody, LimitUploads, Timeout};
use laravel::prelude::*;

use crate::access::Scope;
use crate::http::handlers::{
    branch_updates, branches, changes, commits, file_merges, files, flow_files, health, merge_requests, merges,
    projects, reverts, uploads,
};
use crate::http::middleware::{Audited, audit, can, can_any};

/// Projects, their repositories, and the way from a branch to `prod`.
pub fn routes(route: &mut Router) {
    // A list shows what the caller may see, so nobody needs a scope for it.
    route.get("/projects", projects::index);
    // A clone waits for another host.
    route
        .post("/projects", projects::store)
        .middleware((Timeout::after(5.minutes()), can(Scope::ProjectCreate)));

    route.prefix("/projects/{project}").group(|route| {
        settings(route);
        repository(route);
        publishing(route);
        data(route);
    });
}

fn settings(route: &mut Router) {
    route.get("/", projects::show).middleware(can(Scope::ProjectRead));
    route.patch("/", projects::update).middleware(can(Scope::ProjectUpdate));
    route
        .delete("/", projects::destroy)
        .middleware((Timeout::after(5.minutes()), can(Scope::ProjectDelete)));
    route
        .post("/sync", projects::sync)
        .middleware((Timeout::after(5.minutes()), can(Scope::ProjectUpdate)));
    route.get("/health", health::show).middleware(can(Scope::RunRead));
}

/// The files of the repository, and who changed them.
fn repository(route: &mut Router) {
    route.get("/files", files::index).middleware(can(Scope::FlowRead));
    route
        .get("/files/{*path}", files::show)
        .middleware(can(Scope::FlowRead));
    route
        .get("/flow-files", flow_files::index)
        .middleware(can(Scope::FlowRead));
    route.get("/commits", commits::index).middleware(can(Scope::FlowRead));
    // Somebody may be allowed to write only flows, or only code.
    route
        .post("/commits", commits::store)
        .middleware((LimitBody::megabytes(50), can_any(&[Scope::FlowWrite, Scope::CodeWrite])));
    route.post("/reverts", reverts::store).middleware(can(Scope::FlowWrite));

    // A question that needs a body changes nothing.
    route
        .post("/file-merges", file_merges::store)
        .without_middleware::<audit>()
        .middleware((LimitBody::megabytes(50), audit(Audited::Never), can(Scope::FlowRead)));
}

/// Branches, and the way into `main`.
fn publishing(route: &mut Router) {
    route.get("/branches", branches::index).middleware(can(Scope::FlowRead));
    route
        .post("/branches", branches::store)
        .middleware(can(Scope::FlowWrite));
    route
        .delete("/branches/{branch}", branches::destroy)
        .middleware(can(Scope::FlowWrite));
    route
        .post("/branch-updates", branch_updates::store)
        .middleware((LimitBody::megabytes(50), can(Scope::FlowWrite)));
    route.get("/change", changes::show).middleware(can(Scope::FlowRead));
    route
        .put("/merge-request", merge_requests::update)
        .middleware(can(Scope::FlowWrite));
    // The check and the tests may install the Python environment first.
    route
        .post("/merges", merges::store)
        .middleware((Timeout::after(5.minutes()), can(Scope::FlowPublish)));
}

/// The files that people upload. They go to the disk while they arrive, so their size does not matter here.
fn data(route: &mut Router) {
    route
        .get("/uploads", uploads::index)
        .middleware(can(Scope::ConnectionRead));
    route.post("/uploads", uploads::store).middleware((
        LimitUploads::none(),
        Timeout::after(1.hours()),
        can(Scope::FlowWrite),
    ));
    route
        .delete("/uploads/{upload}", uploads::destroy)
        .middleware(can(Scope::ConnectionWrite));
}
