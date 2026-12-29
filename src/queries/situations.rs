use std::collections::BTreeMap;
use std::sync::Arc;

use datenstrecke_engine::project::Project as Definition;
use indexmap::IndexMap;
use serde_json::{Value, json};

use crate::access::{PROD, branch_of};
use crate::models::{BindingKind, Connection, Project, Run};
use crate::services::blocking;
use crate::services::engine::{self, Shelf, Situation};
use crate::services::git::Repository;

/// The connection that every project has: the files that people have uploaded.
pub const UPLOADS: &str = "project";

impl BindingKind {
    pub fn of(environment: &str) -> Self {
        if environment == PROD { Self::Prod } else { Self::Dev }
    }
}

impl Project {
    /// The newest commit of the branch that an environment follows.
    pub async fn commit_of(&self, environment: &str) -> laravel::Result<String> {
        self.commit_at(None, environment).await
    }

    /// The commit that a branch or the start of an id stands for, or else the one of the environment.
    pub async fn commit_at(&self, reference: Option<&str>, environment: &str) -> laravel::Result<String> {
        let (slug, reference) = (
            self.slug.clone(),
            reference.unwrap_or_else(|| branch_of(environment)).to_owned(),
        );

        blocking(move || Repository::open(&slug)?.commit_id(&reference)).await
    }

    /// The definitions on the branch that an environment follows.
    pub async fn definition(&self, environment: &str) -> laravel::Result<Arc<Definition>> {
        let (slug, branch) = (self.slug.clone(), branch_of(environment).to_owned());

        blocking(move || engine::project(&slug, &Repository::open(&slug)?.commit_id(&branch)?)).await
    }

    /// The project in an environment as it is now.
    pub async fn situation(&self, environment: &str) -> laravel::Result<Situation> {
        let commit = self.commit_of(environment).await?;

        self.situation_at(environment, commit).await
    }

    pub async fn situation_at(&self, environment: &str, commit: String) -> laravel::Result<Situation> {
        let (connections, current) =
            laravel::task::try_join!(self.bound_connections(environment), self.current(environment))?;

        Ok(Situation {
            slug: self.slug.clone(),
            shelf: Shelf::from(self),
            commit,
            environment: environment.to_owned(),
            run_date: laravel::now().date().to_string(),
            params: IndexMap::default(),
            connections,
            data: self.data_folder(),
            current,
            overrides: BTreeMap::new(),
        })
    }

    /// The bindings of one environment with their secrets, as the engine reads them.
    async fn bound_connections(&self, environment: &str) -> laravel::Result<BTreeMap<String, Value>> {
        let kind = BindingKind::of(environment);
        let connections = self.connections().with(Connection::bindings).get().await?;
        let mut found = BTreeMap::from([(UPLOADS.to_owned(), json!({ "type": "local", "root": "uploads" }))]);

        for connection in &connections {
            if let Some(binding) = connection.bindings.iter().find(|binding| binding.kind == kind) {
                found.insert(connection.name.clone(), binding.whole());
            }
        }

        Ok(found)
    }
}

impl crate::models::Binding {
    /// The settings with the secrets in their places.
    pub fn whole(&self) -> Value {
        let mut value = self.config.clone();
        value["type"] = self.driver.clone().into();

        for (field, secret) in self.secrets.iter() {
            value[field.as_str()] = secret.clone().into();
        }

        value
    }
}

impl Run {
    /// The project as this run builds it. `project` has to be loaded.
    pub async fn situation(&self) -> laravel::Result<Situation> {
        let situation = self
            .project
            .situation_at(&self.environment, self.commit.clone())
            .await?;

        Ok(Situation {
            run_date: self.run_date.to_string(),
            params: self
                .params
                .iter()
                .map(|(name, value)| (name.clone(), value.clone()))
                .collect(),
            ..situation
        })
    }
}
