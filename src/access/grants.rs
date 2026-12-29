use std::sync::Arc;

use laravel::db;
use laravel::prelude::*;
use laravel::str::Uuid;
use serde::{Deserialize, Serialize};

use super::scope::covers;
use super::{PROD, Scope};
use crate::models::{Token, User};

/// Where a role counts: everywhere, only in `prod`, or only in the environments of branches.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize, Enum)]
#[serde(rename_all = "snake_case")]
pub enum Environments {
    All,
    Prod,
    Dev,
}

impl Environments {
    /// One environment for each side on which a role with this counts. Every environment that is not `prod` is alike.
    pub const fn sides(self) -> &'static [&'static str] {
        match self {
            Self::All => &[PROD, "dev"],
            Self::Prod => &[PROD],
            Self::Dev => &["dev"],
        }
    }

    fn include(self, environment: &str) -> bool {
        match self {
            Self::All => true,
            Self::Prod => environment == PROD,
            Self::Dev => environment != PROD,
        }
    }
}

/// Everything that somebody holds, read with one query for the whole request.
#[derive(Clone, Debug, Default)]
pub struct Grants {
    held: Arc<[Held]>,
    limit: Option<Arc<Token>>,
}

#[derive(Debug, db::FromRow)]
struct Held {
    #[db(json)]
    scopes: Vec<String>,
    environments: Environments,
    /// Without a project, the role is bound on the instance and counts in every project.
    project: Option<String>,
}

impl Grants {
    pub async fn of(user: &User) -> laravel::Result<Self> {
        if !user.active {
            return Ok(Self::default());
        }

        let held = db::query!(
            "SELECT roles.scopes, role_bindings.environments, projects.slug AS project
             FROM role_bindings
             JOIN roles ON roles.id = role_bindings.role_id
             LEFT JOIN projects ON projects.id = role_bindings.project_id
             WHERE role_bindings.user_id = {user.id}
                OR role_bindings.group_id IN (SELECT group_id FROM group_user WHERE user_id = {user.id})"
        )
        .select_as::<Held>()
        .await?;

        Ok(Self {
            held: held.into(),
            limit: None,
        })
    }

    /// The same, but not more than a token allows in its one project.
    #[must_use]
    pub fn limited_to(self, token: Token) -> Self {
        Self {
            limit: Some(Arc::new(token)),
            ..self
        }
    }

    pub fn token(&self) -> Option<&Token> {
        self.limit.as_deref()
    }

    /// Whether the scope is held. An empty environment stands for any.
    pub fn allow(&self, scope: Scope, project: &str, environment: &str) -> bool {
        if let Some(token) = &self.limit
            && (token.project.slug != project || !token.scopes.iter().any(|pattern| scope.is_covered_by(pattern)))
        {
            return false;
        }

        // A scope that does not depend on the environment counts wherever the role is bound...
        let environment = if scope.is_per_environment() { environment } else { "" };

        self.patterns(project, environment)
            .any(|pattern| scope.is_covered_by(pattern))
    }

    /// Every single scope that is held in a project, with the patterns written out.
    pub fn effective(&self, project: &str, environment: &str) -> Vec<Scope> {
        Scope::ALL
            .iter()
            .copied()
            .filter(|scope| self.allow(*scope, project, environment))
            .collect()
    }

    /// Whether somebody holds all that a pattern stands for, and may therefore hand it on.
    pub fn cover(&self, pattern: &str, project: &str, environment: &str) -> bool {
        let limited = self.limit.as_ref().is_some_and(|token| {
            token.project.slug != project || !token.scopes.iter().any(|limit| covers(limit, pattern))
        });

        (!limited && self.patterns(project, environment).any(|held| covers(held, pattern)))
            || Scope::ALL
                .iter()
                .filter(|scope| scope.is_covered_by(pattern))
                .all(|scope| self.allow(*scope, project, environment))
    }

    /// The projects in which a scope is held.
    pub fn reach(&self, scope: Scope, environment: &str) -> Reach {
        if let Some(token) = &self.limit {
            let slug = token.project.slug.clone();
            return Reach::Only(if self.allow(scope, &slug, environment) {
                vec![slug]
            } else {
                Vec::new()
            });
        }

        let environment = if scope.is_per_environment() { environment } else { "" };
        let mut slugs = Vec::new();

        for held in self
            .held
            .iter()
            .filter(|held| environment.is_empty() || held.environments.include(environment))
        {
            if held.scopes.iter().any(|pattern| scope.is_covered_by(pattern)) {
                match &held.project {
                    Some(slug) => slugs.push(slug.clone()),
                    None => return Reach::Everywhere,
                }
            }
        }

        Reach::Only(slugs)
    }

    fn patterns<'a>(&'a self, project: &'a str, environment: &'a str) -> impl Iterator<Item = &'a str> {
        self.held
            .iter()
            .filter(move |held| held.project.as_deref().is_none_or(|slug| slug == project))
            .filter(move |held| environment.is_empty() || held.environments.include(environment))
            .flat_map(|held| held.scopes.iter().map(String::as_str))
    }
}

/// The projects that somebody can do something in.
#[derive(Debug, PartialEq, Eq)]
pub enum Reach {
    Everywhere,
    Only(Vec<String>),
}

impl Reach {
    pub fn condition(&self) -> db::Condition {
        use crate::models::Project;

        match self {
            // No project has the empty id...
            Self::Everywhere => Project::id.ne(Uuid::nil()),
            Self::Only(slugs) => Project::slug.is_in(slugs.clone()),
        }
    }
}
