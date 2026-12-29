use laravel::http::middleware::Throttle;
use laravel::prelude::*;

use crate::http::handlers::{accounts, gates, session};
use crate::http::middleware::{Audited, audit, identified, in_json, signed_in};

/// The part of the API that needs a session, or starts one. It runs in the `web` group for that reason.
///
/// The first request of a browser gets its session here, and the token against forgery that it needs to sign in.
pub fn sessions(route: &mut Router) {
    route.middleware((in_json, identified)).group(|route| {
        route.get("/session", session::show);

        // Attempts to sign in and up from one address. A single account has a stricter limit of its own.
        route
            .middleware(Throttle::per_hour(100).bucket("sign-in"))
            .group(|route| {
                route.post("/session", session::store);
                route.post("/accounts", accounts::store);
            });

        route.middleware((signed_in, audit(Audited::Writes))).group(|route| {
            route.delete("/session", session::destroy);
            // A browser opens these pages itself, also from a link on another site.
            route.get("/gates/mlflow", gates::mlflow);
            route.get("/gates/notebook", gates::notebook);
        });
    });
}
