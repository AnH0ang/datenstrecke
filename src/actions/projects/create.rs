use datenstrecke_engine::templates::Template;
use laravel::db;
use laravel::model::create;

use super::{describe, fill, people};
use crate::actions::triggers;
use crate::models::{Project, User};
use crate::services::git::check_remote;
use crate::support::Problem;

/// A project that somebody asks for.
pub struct NewProject {
    pub slug: String,
    pub description: String,
    pub origin: Origin,
}

/// Where the first commit of a project comes from.
#[derive(Clone)]
pub enum Origin {
    Template(&'static dyn Template),
    /// A copy of a repository on a git host, to which the project stays connected.
    Remote {
        url: String,
        token: Option<String>,
    },
}

impl NewProject {
    /// Creates the project with everything that belongs to it, or nothing at all. Who asks becomes its administrator.
    pub async fn create(self, actor: &User) -> laravel::Result<Project> {
        let (url, token) = match &self.origin {
            Origin::Template(_) => (String::new(), None),
            Origin::Remote { url, token } => {
                check_remote(url)?;
                (url.clone(), token.clone())
            }
        };

        db::transaction(async |_| {
            // The row comes first. Until this is over, it keeps everybody else away from the name and from its files.
            let mut project = create!(Project {
                slug: &self.slug,
                description: &self.description,
                remote_url: url,
                remote_token: token,
                created_by_id: Some(actor.id),
            })
            .await
            .map_err(|error| {
                if db::is_unique_violation(&error) {
                    return Problem::conflict("slug_taken", format!("There is a project {} already", self.slug)).into();
                }

                error
            })?;
            let furnished = Box::pin(async {
                fill::fill(&project, self.origin.clone(), actor).await?;
                describe(&mut project).await?;
                people::admit(&project, actor).await?;

                triggers::sync(&project).await
            });

            if let Err(error) = furnished.await {
                // The database takes back by itself what was written, and the disk does not.
                fill::clear(&project).await?;

                return Err(error);
            }

            tracing::info!(project = project.slug, "project created");

            Ok(project)
        })
        .await
    }
}
