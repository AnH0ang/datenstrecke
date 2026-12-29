//! The static check: every schema and every expression, before any row is read.

use std::collections::HashSet;
use std::sync::Arc;

use indexmap::IndexMap;
use polars::prelude::*;
use serde::{Deserialize, Serialize};

use crate::flow::Holds;
use crate::learning::ModelSpec;
use crate::project::Diagnostic;
use crate::transforms::{Frames, Known, Transform, Trial};
use crate::verify::aggregate;
use crate::workspace::Workspace;
use crate::{Refusal, types};

/// Columns with their types.
pub type Columns = IndexMap<String, String>;

#[derive(Clone, Debug, Default, PartialEq, Eq, Serialize, Deserialize)]
pub struct Checked {
    pub diagnostics: Vec<Diagnostic>,
    /// Datasets whose schema is known. One that needs data shows up after its first build.
    pub schemas: IndexMap<String, Columns>,
    /// For a query transform: the schema before the first op and after each op.
    pub ops: IndexMap<String, Vec<Columns>>,
}

pub fn shown(schema: &Schema) -> Columns {
    schema
        .iter()
        .map(|(name, kind)| (name.to_string(), types::name(kind)))
        .collect()
}

/// Checks a whole project. Without `python`, the code of the project is not looked into.
pub fn project(workspace: &Workspace, python: bool) -> Checked {
    let mut checker = Checker {
        workspace,
        python,
        diagnostics: Vec::new(),
        schemas: IndexMap::new(),
        models: IndexMap::new(),
        ops: IndexMap::new(),
    };
    checker.run();

    Checked {
        diagnostics: workspace
            .project
            .diagnostics
            .iter()
            .cloned()
            .chain(checker.diagnostics)
            .collect(),
        schemas: checker
            .schemas
            .iter()
            .map(|(name, schema)| (name.clone(), shown(schema)))
            .collect(),
        ops: checker.ops,
    }
}

struct Checker<'a> {
    workspace: &'a Workspace,
    python: bool,
    diagnostics: Vec<Diagnostic>,
    schemas: IndexMap<String, Arc<Schema>>,
    models: IndexMap<String, ModelSpec>,
    ops: IndexMap<String, Vec<Columns>>,
}

impl Checker<'_> {
    fn run(&mut self) {
        let project = &self.workspace.project;
        let broken: HashSet<_> = project.errors().filter_map(|item| item.node.as_deref()).collect();

        for name in project.order() {
            if broken.contains(name.as_str()) {
                continue;
            }

            if let Err((error, at)) = self.step(name) {
                let error = if error.field.is_empty() { error.at(at) } else { error };
                self.diagnostics.push(project.diagnostic(name, &error));
                continue;
            }

            for dataset in project.outputs(name) {
                self.dataset(dataset);
            }
        }

        for (name, query) in project.begun() {
            if query
                .inputs()
                .values()
                .all(|dataset| self.schemas.contains_key(dataset))
                && let Err(error) = self.trial(name, query)
            {
                self.diagnostics.push(project.diagnostic(name, &error));
            }
        }
    }

    /// Derives what a step will write. An error comes with the field at which it is shown when it names none.
    fn step(&mut self, name: &str) -> Result<(), (Refusal, &'static str)> {
        let project = &self.workspace.project;

        if let Some(transform) = project.transforms().get(name) {
            self.transform(name, transform)
                .map_err(|error| (error, transform.blamed()))
        } else {
            let scan = || Ok(self.workspace.scan(&project.datasets()[name])?.collect_schema()?);
            let schema = scan().map_err(|error: Refusal| (error, ""))?;
            self.schemas.insert(name.to_owned(), schema);

            Ok(())
        }
    }

    /// What a transform makes of empty tables.
    fn trial(&mut self, name: &str, transform: &Transform) -> Result<IndexMap<String, Known>, Refusal> {
        let empty = |dataset: &String| {
            let schema = self.schemas.get(dataset)?;

            Some(DataFrame::empty_with_schema(schema).lazy())
        };
        let frames: Frames = transform
            .inputs()
            .iter()
            .filter_map(|(port, dataset)| Some((port.clone(), empty(dataset)?)))
            .collect();
        let models = transform
            .inputs()
            .iter()
            .filter_map(|(port, dataset)| Some((port.clone(), self.models.get(dataset)?.clone())))
            .collect();
        let python = self.python.then_some(&*self.workspace.python);
        let mut trial = Trial {
            context: &self.workspace.context,
            frames,
            models,
            stages: Vec::new(),
            python,
        };
        let found = transform.check(&mut trial);

        if !trial.stages.is_empty() {
            self.ops
                .insert(name.to_owned(), trial.stages.iter().map(shown).collect());
        }

        found
    }

    /// Asks the transform what it makes of empty tables. The last snapshot tells what only a build can know.
    fn transform(&mut self, name: &str, transform: &Transform) -> Result<(), Refusal> {
        let project = &self.workspace.project;
        let known = transform
            .inputs()
            .values()
            .all(|dataset| self.schemas.contains_key(dataset) || project.holds(dataset) == Holds::Model);
        let mut outputs = if known {
            self.trial(name, transform)?
        } else {
            IndexMap::new()
        };

        for (port, dataset) in transform.outputs() {
            let manifest = self.workspace.snapshot(dataset)?;

            match (outputs.shift_remove(port), manifest) {
                (_, Some(manifest)) if manifest.model.is_some() => {
                    let spec = manifest
                        .model
                        .as_ref()
                        .map(|model| model.spec.clone())
                        .unwrap_or_default();
                    self.models.insert(dataset.clone(), spec);
                }
                (Some(Known::Model(spec)), _) => _ = self.models.insert(dataset.clone(), spec),
                (Some(Known::Table(frame)), _) => {
                    // Running the plan on no rows finds type errors that the schema does not show.
                    let schema = Arc::clone(frame.collect()?.schema());
                    self.schemas.insert(dataset.clone(), schema);
                }
                (None, Some(manifest)) if manifest.output.is_some() => {
                    let schema = self.workspace.store.scan(&manifest)?.collect_schema()?;
                    self.schemas.insert(dataset.clone(), schema);
                }
                _ => {}
            }
        }

        Ok(())
    }

    /// The checks of a dataset, and whether it can be written where it lives.
    fn dataset(&mut self, name: &str) {
        let (project, context) = (&self.workspace.project, &self.workspace.context);
        let Some(spec) = project.datasets().get(name) else {
            return;
        };

        if let Some(connection) = spec.place.connection.as_deref().filter(|connection| {
            project.origin(name).is_some() && !self.workspace.connections.contains_key(*connection)
        }) {
            let message = format!(
                "{connection} has no binding in {}, so {name} cannot be written here",
                context.environment
            );
            let error = Refusal::new(message).at("connection").with_code("no_binding");
            self.diagnostics.push(project.diagnostic(name, &error).warning());
        }

        let Some(schema) = self.schemas.get(name) else { return };

        for (index, check) in spec.checks.iter().enumerate() {
            let frame = DataFrame::empty_with_schema(schema).lazy();

            if let Err(error) = aggregate(frame, &IndexMap::from([("check", check)]), context) {
                let error = if error.field.is_empty() {
                    error.at(format!("checks.{index}.{}", check.tag()))
                } else {
                    error
                };
                self.diagnostics.push(project.diagnostic(name, &error));
            }
        }
    }
}
