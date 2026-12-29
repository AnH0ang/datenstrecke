use laravel::model::update;
use serde::Serialize;

use crate::access::PROD;
use crate::models::{Binding, BindingKind, Connection, Project};
use crate::services::blocking;
use crate::services::engine::{self, Question};
use crate::services::git::{MAIN, Repository};
use crate::support::Problem;

/// How it went to list the root of a connection.
#[derive(Debug, Serialize)]
pub struct Probe {
    pub ok: bool,
    pub error: String,
    pub entries: usize,
}

/// Lists the root of a connection, and remembers how that ended.
pub async fn probe(project: &Project, connection: &Connection, kind: BindingKind) -> laravel::Result<Probe> {
    let environment = environment_with(project, kind).await?;
    let situation = project.situation(&environment).await?;
    let question = Question::Browse {
        connection: connection.name.clone(),
        prefix: String::new(),
    };
    let (entries, error) = match engine::answer(situation, question).await {
        Ok(answer) => (answer.value.as_array().map_or(0, Vec::len), String::new()),
        Err(error) => match error.downcast_ref::<Problem>() {
            // This says nothing about the connection...
            Some(problem) if problem.reason().code == "runtime_offline" => return Err(error),
            Some(problem) => (0, problem.to_string()),
            None => return Err(error),
        },
    };
    let binding = connection.bindings().filter(Binding::kind.eq(kind));
    update!(binding {
        tested_at: Some(laravel::now().timestamp()),
        test_error: error.chars().take(500).collect::<String>(),
    })
    .await?;

    Ok(Probe {
        ok: error.is_empty(),
        error,
        entries,
    })
}

/// An environment that uses the bindings of a kind: `prod`, or the one of any branch.
async fn environment_with(project: &Project, kind: BindingKind) -> laravel::Result<String> {
    if kind == BindingKind::Prod {
        return Ok(PROD.to_owned());
    }

    let slug = project.slug.clone();
    let branches = blocking(move || Repository::open(&slug)?.branches()).await?;

    branches
        .into_iter()
        .map(|branch| branch.name)
        .find(|name| name != MAIN)
        .ok_or_else(|| Problem::new("no_branch", "Create a branch first. Dev bindings are used on branches").into())
}
