use std::collections::BTreeMap;

use laravel::model::update;
use laravel::task;
use serde_json::Value;

use crate::access::PROD;
use crate::actions::runs::NewRun;
use crate::actions::{projects, triggers};
use crate::jobs::PushRemote;
use crate::models::{MergeRequest, MergeRequestStatus, Project, Run, User};
use crate::services::engine::{self, Question};
use crate::services::git::{Author, Branch, MAIN, Merged, Repository};
use crate::services::{blocking, git};
use crate::support::{Detail, Problem};

/// Merges a branch into `main`, if it works there, and brings everything up to date that follows `main`. Returns the
/// new commit of `main`, and the build of `prod` if one is wanted.
pub async fn publish(
    project: &mut Project,
    branch: &str,
    build: bool,
    actor: &User,
) -> laravel::Result<(String, Option<Run>)> {
    let (slug, name) = (project.slug.clone(), branch.to_owned());
    let current = blocking(move || ready(&Repository::open(&slug)?, &name)).await?;
    examine(project, branch, &current.commit.id).await?;
    let commit = merge(project, current, actor).await?;
    tracing::info!(project = project.slug, branch, commit, "branch published");

    projects::describe(project).await?;
    triggers::sync(project).await?;

    if !project.remote_url.is_empty() {
        PushRemote { project_id: project.id }.dispatch().await?;
    }

    let wanted = NewRun {
        environment: PROD.to_owned(),
        ..NewRun::default()
    };
    let run = if build {
        Some(wanted.start(project, actor).await?)
    } else {
        None
    };

    Ok((commit, run))
}

/// A branch that brings something to `main`, and has everything that is there.
fn ready(repository: &Repository, name: &str) -> laravel::Result<Branch> {
    let branch = repository
        .branch(name)?
        .filter(|branch| branch.name != MAIN)
        .ok_or_else(|| Problem::new("unknown_ref", format!("No branch {name}")))?;

    if branch.behind > 0 {
        return Err(Problem::conflict("behind_main", "main has newer commits. Update the branch first").into());
    }

    if branch.ahead == 0 {
        return Err(Problem::new("nothing_to_do", "The branch changes nothing").into());
    }

    Ok(branch)
}

/// Checks a commit as `prod` would see it, and runs its flow tests as on the page of the branch.
async fn examine(project: &Project, branch: &str, commit: &str) -> laravel::Result<()> {
    let (in_prod, on_branch) = task::try_join!(
        project.situation_at(PROD, commit.to_owned()),
        project.situation_at(branch, commit.to_owned())
    )?;
    let (checked, tested) = task::try_join!(
        engine::answer(in_prod, Question::Inspect),
        engine::answer(on_branch, Question::Test)
    )?;

    checks_passed(&checked.value)?;
    tests_passed(&tested.value)?;

    Ok(())
}

fn text(item: &Value, field: &str) -> String {
    item[field].as_str().unwrap_or_default().to_owned()
}

fn checks_passed(checked: &Value) -> Result<(), Problem> {
    let wrong: Vec<_> = checked["diagnostics"]
        .as_array()
        .into_iter()
        .flatten()
        .filter(|item| item["severity"] == "error")
        .collect();
    let Some(first) = wrong.first() else { return Ok(()) };
    let (file, line, reason) = (text(first, "file"), &first["line"], text(first, "message"));
    let others = wrong
        .iter()
        .skip(1)
        .take(19)
        .map(|item| Detail::new(text(item, "code"), text(item, "message"), text(item, "node")));

    Err(Problem::new(
        "check_failed",
        format!("The check in prod failed. {file}:{line}: {reason}"),
    )
    .with_details(others))
}

fn tests_passed(tested: &Value) -> Result<(), Problem> {
    let tests: Vec<_> = tested["tests"].as_array().into_iter().flatten().collect();
    let broken: Vec<_> = tests.iter().filter(|test| test["passed"] != true).collect();
    let Some(first) = broken.first() else { return Ok(()) };
    let (name, file, message) = (text(first, "name"), text(first, "file"), text(first, "message"));
    let (name, reason) = (
        if name.is_empty() { file } else { name },
        message.lines().next().unwrap_or_default(),
    );
    let others = broken
        .iter()
        .skip(1)
        .take(19)
        .map(|test| Detail::new("test_failed", text(test, "message"), text(test, "name")));

    Err(Problem::new(
        "tests_failed",
        format!("{} of {} flow tests fail. {name}: {reason}", broken.len(), tests.len()),
    )
    .with_details(others))
}

/// Merges exactly the commit that was examined, although the branch or `main` may have moved on since then.
async fn merge(project: &Project, examined: Branch, actor: &User) -> laravel::Result<String> {
    let request = MergeRequest::open_for(project, &examined.name).first().await?;
    let message = match &request {
        Some(request) => format!("{}\n\n{}", request.title, request.description)
            .trim()
            .to_owned(),
        None => format!("Publish {}", examined.name),
    };
    let (slug, author) = (project.slug.clone(), Author::from(actor));
    let commit = blocking(move || {
        let repository = Repository::open(&slug)?;
        ready(&repository, &examined.name)?;

        match repository.merge(&examined.commit.id, git::MAIN, &message, &author, &BTreeMap::new())? {
            Merged::Done(commit) => Ok(commit),
            Merged::Conflicting(conflicts) => {
                let details = conflicts.into_keys().map(|path| Detail::new("conflict", path, None));
                let message = "main has changed the same lines. Update the branch first";

                Err(Problem::conflict("conflict", message).with_details(details).into())
            }
        }
    })
    .await?;

    if let Some(mut request) = request {
        update!(request {
            status: MergeRequestStatus::Merged,
            merged_by_id: Some(actor.id),
            merged_commit: &commit,
        })
        .await?;
    }

    Ok(commit)
}
