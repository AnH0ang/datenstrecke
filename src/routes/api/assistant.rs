use laravel::http::middleware::Throttle;
use laravel::prelude::*;

use crate::access::Scope;
use crate::http::handlers::{answers, conversations, language_models};
use crate::http::middleware::can;

/// The assistant, and the language models that a project has connected for it.
pub fn routes(route: &mut Router) {
    route.prefix("/projects/{project}").group(|route| {
        route
            .get("/language-models", language_models::index)
            .middleware(can(Scope::ConnectionRead));
        route
            .put("/language-models/{name}", language_models::update)
            .middleware(can(Scope::ConnectionWrite));
        route
            .delete("/language-models/{name}", language_models::destroy)
            .middleware(can(Scope::ConnectionWrite));
        route
            .post("/language-models/{name}/test", language_models::test)
            .middleware((
                can(Scope::ConnectionWrite),
                Throttle::per_minute(10).bucket("language-model-tests"),
            ));

        route
            .get("/conversations/latest", conversations::latest)
            .middleware(can(Scope::AssistantUse));
        route
            .delete("/conversations/{conversation}", conversations::destroy)
            .middleware(can(Scope::AssistantUse));
        // One question takes up to 25 of them, and quick models need two seconds for each.
        route
            .post("/conversations/{conversation}/answers", answers::store)
            .middleware((can(Scope::AssistantUse), Throttle::per_minute(60).bucket("answers")));
    });
}
