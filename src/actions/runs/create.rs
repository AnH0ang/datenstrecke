use datenstrecke_engine::plan::targets_resolve;
use indexmap::IndexMap;
use laravel::model::create;
use laravel::time::civil::Date;
use serde_json::{Map, Value};

use crate::jobs::PlanRun;
use crate::models::{Project, Run, RunStatus, User};
use crate::services::{blocking, engine};
use crate::support::Problem;

/// A build that somebody asks for.
#[derive(Clone, Debug, Default)]
pub struct NewRun {
    pub environment: String,
    /// Empty for everything that does not run only on request.
    pub targets: Vec<String>,
    /// What runs only on request and is wanted as well.
    pub include: Vec<String>,
    pub force: bool,
    pub params: Map<String, Value>,
    pub run_date: Option<Date>,
    /// The name of the trigger that asks.
    pub trigger: String,
}

impl NewRun {
    pub async fn start(self, project: &Project, actor: &User) -> laravel::Result<Run> {
        let commit = project.commit_of(&self.environment).await?;
        let targets = self.resolved(&project.slug, &commit).await?;
        let run = create!(Run {
            project_id: project.id,
            environment: self.environment,
            commit,
            targets,
            params: self.params,
            run_date: self.run_date.unwrap_or_else(|| laravel::now().date()),
            force: self.force,
            status: RunStatus::Queued,
            trigger: self.trigger,
            created_by_id: actor.id,
        })
        .await?;

        PlanRun { run_id: run.id }.dispatch().await?;
        tracing::info!(run = %run.id, project = project.slug, environment = run.environment, "run created");

        Ok(run)
    }

    /// Refuses at once what cannot be built, so that nobody has to look for the reason in a failed run.
    async fn resolved(&self, slug: &str, commit: &str) -> laravel::Result<Vec<String>> {
        let (slug, commit, environment) = (slug.to_owned(), commit.to_owned(), self.environment.clone());
        let (mut targets, include, params) = (self.targets.clone(), self.include.clone(), self.params.clone());

        blocking(move || {
            let project = engine::project(&slug, &commit)?;

            if let Some(error) = project.errors().next() {
                let message = format!("{}:{}: {}", error.file, error.line, error.message);

                return Err(Problem::new("invalid_definition", message).into());
            }

            let refused = |error: datenstrecke_engine::Refusal| Problem::new("invalid_request", error.message);

            if !include.is_empty() {
                targets = targets_resolve(&project, &targets).map_err(refused)?;
                targets.extend(include);
            }

            targets_resolve(&project, &targets).map_err(refused)?;

            if let Some(manifest) = &project.manifest {
                manifest
                    .values(&environment, &params.into_iter().collect::<IndexMap<_, _>>())
                    .map_err(refused)?;
            }

            let mut seen = std::collections::HashSet::new();
            targets.retain(|target| seen.insert(target.clone()));

            Ok(targets)
        })
        .await
    }
}
