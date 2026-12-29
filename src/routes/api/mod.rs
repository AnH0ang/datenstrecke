//! `/api/v1`. The order follows `resources/openapi.yaml`, and a test compares the two.

use laravel::http::middleware::{LimitBody, Timeout};
use laravel::prelude::*;

mod access;
mod assistant;
mod builds;
mod connections;
mod datasets;
mod instance;
mod models;
mod notebooks;
mod projects;
mod sessions;

pub use sessions::sessions;

use crate::http::middleware::{Audited, audit, identified, signed_in};

pub fn routes(route: &mut Router) {
    instance::public(route);

    // A question to the engine takes as long as `DATENSTRECKE_PATIENCE` allows, and ends with a reason of its own then.
    let patience = Timeout::after(3.minutes());

    // Unsaved files come along with many questions.
    route
        .middleware((patience, LimitBody::megabytes(50)))
        .middleware((identified, signed_in, audit(Audited::Writes)))
        .group(|route| {
            instance::routes(route);
            access::routes(route);
            projects::routes(route);
            connections::routes(route);
            builds::routes(route);
            datasets::routes(route);
            models::routes(route);
            notebooks::routes(route);
            assistant::routes(route);
        });
}
