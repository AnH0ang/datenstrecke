use datenstrecke_engine::templates;
use laravel::http::{Created, NoContent};
use laravel::model::update;
use laravel::prelude::*;
use laravel::validation::{Sometimes, invalid};
use serde::Serialize;

use crate::access::{PROD, Scope};
use crate::actions::projects::{self, NewProject, Origin};
use crate::http::middleware::Caller;
use crate::models::Project;
use crate::queries::Health;
use crate::services::git::{check_remote, same_host};

#[derive(Serialize)]
pub struct Projects {
    projects: Vec<Overview>,
}

/// A project with the health of `prod`.
#[derive(Serialize)]
struct Overview {
    #[serde(flatten)]
    project: Project,
    health: Health,
}

/// The projects that the caller can see, each with the health of `prod`.
pub async fn index(caller: Caller) -> laravel::Result<Json<Projects>> {
    let projects = Project::query()
        .filter(caller.grants.reach(Scope::ProjectRead, "").condition())
        .order_by(Project::slug)
        .get()
        .await?;
    let ids: Vec<_> = projects.iter().map(|project| project.id).collect();
    let mut healths = Health::of(&ids, PROD).await?;

    Ok(Json(Projects {
        projects: projects
            .into_iter()
            .map(|project| Overview {
                health: healths.remove(&project.id).unwrap_or_default(),
                project,
            })
            .collect(),
    }))
}

#[laravel::input]
#[validate(authenticated)]
pub struct StoreProject {
    /// Its name in every address.
    #[validate(
        bail,
        required,
        max_length(64),
        regex(r"\A[a-z][a-z0-9_-]*\z").message("Use lower-case letters, digits, - and _"),
        unique(Project::slug)
    )]
    slug: String,
    #[serde(default)]
    #[validate(max_length(500))]
    description: String,
    #[serde(default = "empty")]
    template: String,
    /// A repository to start from, in the place of a template.
    #[serde(default)]
    #[validate(max_length(500))]
    remote_url: String,
    #[serde(default)]
    #[validate(max_length(1000))]
    remote_token: String,
}

fn empty() -> String {
    "empty".to_owned()
}

/// Creates a project from a template or from a git repository. The caller becomes its administrator.
pub async fn store(caller: Caller, Valid(input): Valid<StoreProject>) -> laravel::Result<Created<Project>> {
    let Some(template) = templates::find(&input.template) else {
        invalid!(template => "There is no such template");
    };
    let origin = if input.remote_url.is_empty() {
        Origin::Template(template)
    } else {
        Origin::Remote {
            url: input.remote_url,
            token: Some(input.remote_token).filter(|token| !token.is_empty()),
        }
    };
    let wanted = NewProject {
        slug: input.slug,
        description: input.description,
        origin,
    };

    Ok(Created(wanted.create(&caller.user).await?))
}

/// One project, with the git host it is connected to and which old snapshots it keeps.
pub async fn show(project: Project) -> Json<Project> {
    Json(project)
}

#[laravel::input]
#[validate(authenticated)]
pub struct UpdateProject {
    /// Empty for a project that is connected to no git host.
    #[validate(max_length(500))]
    remote_url: Sometimes<Option<String>>,
    #[validate(required, max_length(1000))]
    remote_token: Sometimes<String>,
    #[validate(between(1, 1000))]
    keep_snapshots: Sometimes<i64>,
    #[validate(between(0, 3650))]
    keep_days: Sometimes<i64>,
}

/// Changes the git host of a project and which old snapshots it keeps. What is left out keeps its value.
pub async fn update(mut project: Project, Valid(input): Valid<UpdateProject>) -> laravel::Result<Json<Project>> {
    let remote_url = input.remote_url.present().map(|url| url.clone().unwrap_or_default());

    if let Some(url) = remote_url.as_deref().filter(|url| !url.is_empty()) {
        check_remote(url)?;
    }

    let known = project.clone();
    let remote_url = remote_url.unwrap_or_else(|| known.remote_url.clone());
    // The token is for the host that somebody has typed it in for. Another one must not get to see it.
    let kept = known
        .remote_token
        .as_deref()
        .filter(|_| same_host(&remote_url, &known.remote_url));
    update!(project {
        remote_url: remote_url,
        remote_token: input.remote_token.present().or(kept).cloned(),
        keep_snapshots: input.keep_snapshots.present().copied().unwrap_or(known.keep_snapshots),
        keep_days: input.keep_days.present().copied().unwrap_or(known.keep_days),
    })
    .await?;

    Ok(Json(project))
}

/// Pushes every branch to the connected git host, and says how that went.
pub async fn sync(mut project: Project) -> laravel::Result<Json<Project>> {
    projects::push(&mut project).await?;

    Ok(Json(project))
}

#[laravel::input]
#[validate(authenticated)]
pub struct DeleteProject {
    /// The name of the project once more.
    #[validate(required)]
    confirm: String,
}

/// Deletes a project with its repository, runs, snapshots and uploads.
pub async fn destroy(project: Project, Valid(input): Valid<DeleteProject>) -> laravel::Result<NoContent> {
    if input.confirm != project.slug {
        invalid!(confirm => format!("Write {} to delete the project", project.slug));
    }

    projects::delete(project).await?;

    Ok(NoContent)
}
