use laravel::http::Created;
use laravel::prelude::*;
use serde::Serialize;

use crate::actions::notebooks;
use crate::http::middleware::Caller;
use crate::http::resources::NotebookSessionResource;
use crate::models::Project;

#[laravel::query]
pub struct Filters {
    env: String,
}

#[derive(Serialize)]
pub struct Notebooks {
    notebooks: Vec<Notebook>,
    sessions: Vec<NotebookSessionResource>,
}

#[derive(Serialize)]
struct Notebook {
    path: String,
    size: usize,
}

/// The notebooks on the branch of an environment, and everybody's open sessions in it.
pub async fn index(project: Project, Query(Filters { env }): Query<Filters>) -> laravel::Result<Json<Notebooks>> {
    let (files, sessions) = laravel::task::try_join!(project.notebooks(&env), project.open_sessions(&env))?;

    Ok(Json(Notebooks {
        notebooks: files
            .into_iter()
            .map(|file| Notebook {
                path: file.path,
                size: file.size,
            })
            .collect(),
        sessions: sessions.iter().map(Into::into).collect(),
    }))
}

#[laravel::input]
#[validate(authenticated)]
pub struct NewNotebook {
    #[validate(required)]
    branch: String,
    #[validate(required, max_length(64), regex(r"\A[a-z][a-z0-9_]*\z"))]
    name: String,
    /// The notebook starts with a cell that loads it.
    #[validate(regex(r"\A[a-z0-9_.]*\z"))]
    dataset: Option<String>,
}

#[derive(Serialize)]
pub struct Added {
    path: String,
}

/// Commits a new notebook to a branch, empty or with a dataset already loaded.
pub async fn store(
    project: Project,
    caller: Caller,
    Valid(input): Valid<NewNotebook>,
) -> laravel::Result<Created<Added>> {
    let text = notebooks::template(&input.name, input.dataset.as_deref());
    let message = format!("Add the notebook {}", input.name);
    let path = notebooks::add(&project, &input.branch, &input.name, text, &message, &caller.user).await?;

    Ok(Created(Added { path }))
}
