use laravel::http::middleware::{LimitBody, PreventRequestForgery, Timeout};
use laravel::prelude::*;

use super::api;
use crate::http::handlers::{contract, runtime, social, studio};
use crate::services::runtime::patience;

pub fn routes(route: &mut Router) {
    route.prefix("/api/v1").group(api::sessions);

    route.get("/auth/{provider}/redirect", social::redirect);
    route.get("/auth/{provider}/callback", social::callback);

    // Only other processes of this application can ask here, and they prove it with the key of the application. The
    // first question about a project may install its Python, and one can bring all of its files along.
    route
        .prefix("/runtime")
        .middleware((Timeout::after(patience()), LimitBody::megabytes(100)))
        .without_middleware::<PreventRequestForgery>()
        .group(|route| {
            route.post("/questions", runtime::answer);
            route.post("/notebooks", runtime::start);
        });

    route.get("/openapi.yaml", contract::show);

    route.get("/", studio::show);
    route.fallback(studio::show);
}
