use laravel::http::{Created, NoContent};
use laravel::prelude::*;
use laravel::time::Timestamp;
use serde::Serialize;

use crate::access::environment_of;
use crate::actions::branches;
use crate::models::Project;
use crate::services::blocking;
use crate::services::git::{Branch, MAIN, Repository};

#[derive(Serialize)]
pub struct Branches {
    branches: Vec<Shown>,
}

/// A branch, and what its environment holds.
#[derive(Serialize)]
struct Shown {
    #[serde(flatten)]
    branch: Branch,
    environment: String,
    /// Whether it changes only through a publish.
    protected: bool,
    storage: i64,
    last_built_at: Option<Timestamp>,
}

/// Every branch with its last commit, its distance to `main`, and what its environment stores.
pub async fn index(project: Project) -> laravel::Result<Json<Branches>> {
    let slug = project.slug.clone();
    let found = blocking(move || Repository::open(&slug)?.branches()).await?;
    let environments: Vec<_> = found
        .iter()
        .map(|branch| environment_of(&branch.name).to_owned())
        .collect();
    let mut usage = project.usage(&environments).await?;

    Ok(Json(Branches {
        branches: found
            .into_iter()
            .zip(environments)
            .map(|(branch, environment)| {
                let usage = usage.remove(&environment).unwrap_or_default();

                Shown {
                    protected: branch.name == MAIN,
                    branch,
                    environment,
                    storage: usage.storage,
                    last_built_at: usage.last_built_at,
                }
            })
            .collect(),
    }))
}

#[laravel::input]
#[validate(authenticated)]
pub struct StoreBranch {
    #[validate(required, max_length(100))]
    name: String,
    /// A branch or a commit.
    #[serde(default = "main")]
    #[validate(max_length(100))]
    start: String,
}

fn main() -> String {
    MAIN.to_owned()
}

#[derive(Serialize)]
pub struct Started {
    name: String,
    commit: String,
}

/// Creates a branch. Its environment starts with the snapshots of the one it comes from, and copies no data.
pub async fn store(project: Project, Valid(input): Valid<StoreBranch>) -> laravel::Result<Created<Started>> {
    let commit = branches::create(&project, &input.name, &input.start).await?;

    Ok(Created(Started {
        name: input.name,
        commit,
    }))
}

/// Deletes a branch and its environment, and closes its open merge request.
pub async fn destroy(project: Project, Params((_, name)): Params<(String, String)>) -> laravel::Result<NoContent> {
    branches::delete(&project, &name).await?;

    Ok(NoContent)
}
