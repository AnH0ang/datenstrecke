use laravel::config;
use laravel::config::cors::{Allowed, Cors};

/// The Studio is served from the origin of the API, and nothing else in a browser may call it.
#[config::section]
fn cors() -> Cors {
    Cors {
        paths: Vec::new(),
        origins: Allowed::only([""; 0]),
        ..Cors::default()
    }
}
