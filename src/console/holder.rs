use laravel::console::clap;

use crate::access::Environments;
use crate::actions::access::Principal;
use crate::models::{Group, Project, Role, User};
use crate::support::Problem;

/// A role for somebody, as the commands about roles take it.
#[derive(clap::Args)]
pub struct Holder {
    /// The name of the role, such as `instance-admin`.
    role: String,
    /// The e-mail address of a person, or the name of a group with `--group`.
    principal: String,
    /// The role is for a group.
    #[arg(long)]
    group: bool,
    /// The project. Without one, the role counts on the instance and in every project.
    #[arg(long)]
    project: Option<String>,
    /// Where the role counts: `all`, `prod` or `dev`.
    #[arg(long, default_value = "all", value_parser = environments)]
    environments: Environments,
}

/// What the names stand for.
pub struct Found {
    pub role: Role,
    pub principal: Principal,
    pub project: Option<Project>,
    pub environments: Environments,
}

impl Holder {
    pub async fn find(&self) -> laravel::Result<Found> {
        let role = Role::first_where(Role::name.eq(&self.role) & Role::name.ne(Role::TRIGGER))
            .await?
            .ok_or_else(|| Problem::new("unknown_role", format!("No role {}", self.role)))?;
        let principal = if self.group {
            Principal::Group(Group::known(&self.principal).await?)
        } else {
            Principal::User(User::at(&self.principal).await?)
        };
        let project = match &self.project {
            Some(slug) => Some(
                Project::first_where(Project::slug.eq(slug))
                    .await?
                    .ok_or_else(|| Problem::new("unknown_project", format!("No project {slug}")))?,
            ),
            None => None,
        };

        Ok(Found {
            role,
            principal,
            project,
            environments: self.environments,
        })
    }

    /// Such as "viewer in shop", for the message at the end.
    pub fn describe(&self) -> String {
        let place = self
            .project
            .as_ref()
            .map_or_else(|| "on the instance".to_owned(), |project| format!("in {project}"));

        format!("{} {place}", self.role)
    }

    pub fn principal(&self) -> &str {
        &self.principal
    }
}

fn environments(name: &str) -> Result<Environments, String> {
    serde_json::from_value(name.into()).map_err(|_| "use all, prod or dev".to_owned())
}
