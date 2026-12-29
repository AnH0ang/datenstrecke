use std::collections::{BTreeMap, HashMap};
use std::path::PathBuf;
use std::sync::Arc;

use datenstrecke_engine::connections::Connection;
use datenstrecke_engine::expression::Context;
use datenstrecke_engine::project::Project;
use datenstrecke_engine::python::Python;
use datenstrecke_engine::workspace::{Connections, Workspace};
use indexmap::IndexMap;
use serde::{Deserialize, Serialize};
use serde_json::Value;

use super::python::Interpreter;
use super::{Shelf, project_with, store};
use crate::services::folders;
use crate::support::Problem;

/// One project in one environment at one moment, with all that the engine has to know for a question or a step.
///
/// It is gathered from the database once, and then goes to a thread, or to another process that computes.
#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Situation {
    pub slug: String,
    pub shelf: Shelf,
    pub commit: String,
    pub environment: String,
    pub run_date: String,
    #[serde(default)]
    pub params: IndexMap<String, Value>,
    /// The bindings of the environment with their secrets.
    #[serde(default)]
    pub connections: BTreeMap<String, Value>,
    /// Where `local` connections of the project may lead.
    pub data: PathBuf,
    /// Dataset to the fingerprint of its current snapshot.
    #[serde(default)]
    pub current: HashMap<String, String>,
    /// Texts that nobody has committed yet, by path.
    #[serde(default)]
    pub overrides: BTreeMap<String, String>,
}

impl Situation {
    pub fn project(&self) -> laravel::Result<Arc<Project>> {
        project_with(&self.slug, &self.commit, &self.overrides)
    }

    pub fn workspace(&self) -> laravel::Result<Workspace> {
        self.workspace_with(Arc::new(Interpreter::new(&self.slug, &self.commit)))
    }

    pub fn workspace_with(&self, python: Arc<dyn Python>) -> laravel::Result<Workspace> {
        let project = self.project()?;
        let params = match &project.manifest {
            Some(manifest) => manifest
                .values(&self.environment, &self.params)
                .map_err(Problem::from)?,
            None => IndexMap::new(),
        };
        let context = Context {
            run_date: self.run_date.clone(),
            environment: self.environment.clone(),
            params,
        };

        Ok(Workspace {
            connections: Arc::new(self.connections()?),
            current: self.current.clone(),
            ..Workspace::new(project, context, store(&self.shelf)?, python)
        })
    }

    /// The connections, with every `local` one below the folder of the project.
    pub fn connections(&self) -> laravel::Result<Connections> {
        let mut found = Connections::new();

        for (name, value) in &self.connections {
            let mut value = value.clone();

            if value["type"] == "local" {
                let root = folders::below(&self.data, value["root"].as_str().unwrap_or_default())?;
                value["root"] = root.to_string_lossy().into_owned().into();
            }

            let connection = Connection::parse(&value).map_err(|errors| {
                let first = errors.into_iter().next().map(|error| error.message).unwrap_or_default();
                Problem::new("connection", format!("The connection {name} is not valid: {first}"))
            })?;
            found.insert(name.clone(), connection);
        }

        Ok(found)
    }
}
