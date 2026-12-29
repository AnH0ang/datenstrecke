use laravel::prelude::*;

use crate::access::Scope;
use crate::http::handlers::{evaluations, model_cards, model_notes, model_pointers, model_versions, models};
use crate::http::middleware::{Audited, audit, can};

/// The versions of models, and how good they are.
pub fn routes(route: &mut Router) {
    route.prefix("/projects/{project}/models/{node}").group(|route| {
        route.get("/", models::show).middleware(can(Scope::ModelRead));
        route
            .get("/training", models::training)
            .middleware(can(Scope::ModelRead));
        route.get("/code", models::code).middleware(can(Scope::ModelRead));
        route
            .post("/notebooks", models::notebook)
            .middleware(can(Scope::CodeWrite));
        route
            .put("/card", model_cards::update)
            .middleware(can(Scope::ModelWrite));
        route
            .put("/pointer", model_pointers::update)
            .middleware(can(Scope::ModelPromote));
    });

    route
        .prefix("/projects/{project}/models/{node}/versions/{fingerprint}")
        .group(|route| {
            route
                .get("/card", model_cards::export)
                .middleware(can(Scope::ModelRead));
            route
                .put("/note", model_notes::update)
                .middleware(can(Scope::ModelWrite));
            route
                .get("/tree", model_versions::tree)
                .middleware(can(Scope::ModelRead));
            // A question that needs a body changes nothing.
            route
                .post("/score", model_versions::score)
                .without_middleware::<audit>()
                .middleware((audit(Audited::Never), can(Scope::ModelRead)));
            // Its values come from rows of the training data.
            route
                .post("/counterfactuals", model_versions::counterfactuals)
                .middleware(can(Scope::DatasetPreview));
        });

    route
        .prefix("/projects/{project}/evaluations/{node}/{fingerprint}")
        .group(|route| {
            route.get("/", evaluations::show).middleware(can(Scope::ModelRead));
            route
                .post("/rows", evaluations::rows)
                .middleware(can(Scope::DatasetPreview));
        });
}
