use std::collections::BTreeMap;

use datenstrecke_engine::expression::Context;
use indexmap::IndexMap;
use laravel::prelude::*;
use serde::Serialize;

use crate::access::branch_of;
use crate::models::Project;
use crate::services::git::Repository;
use crate::services::{blocking, engine};
use crate::support::Problem;

#[laravel::query]
pub struct In {
    #[validate(required)]
    env: String,
}

#[laravel::input]
#[validate(authenticated)]
pub struct Shown {
    /// Unsaved text of flows and of the manifest, by path.
    #[serde(default)]
    overrides: BTreeMap<String, String>,
    #[validate(required)]
    node: String,
}

#[derive(Serialize)]
pub struct Code {
    code: String,
}

/// A query or sql transform as Polars code.
pub async fn show(
    project: Project,
    Query(In { env }): Query<In>,
    Valid(Shown { overrides, node }): Valid<Shown>,
) -> laravel::Result<Json<Code>> {
    let overrides = engine::overrides(overrides)?;
    let run_date = laravel::now().date().to_string();
    let code = blocking(move || {
        let commit = Repository::open(&project.slug)?.commit_id(branch_of(&env))?;
        let definition = engine::project_with(&project.slug, &commit, &overrides)?;
        let transform = definition
            .transforms()
            .get(&node)
            .ok_or_else(|| Problem::new("unknown_node", format!("{node} has errors. Fix them to see its code")))?;
        let params = match &definition.manifest {
            Some(manifest) => manifest.values(&env, &IndexMap::new()).map_err(Problem::from)?,
            None => IndexMap::new(),
        };
        let context = Context {
            run_date,
            environment: env,
            params,
        };

        Ok(transform
            .export(&node, &context)
            .map_err(|error| Problem::new("no_code", error.message))?)
    })
    .await?;

    Ok(Json(Code { code }))
}
