//! A project in one environment, and what its transforms read there.

use std::collections::HashMap;
use std::sync::Arc;

use indexmap::IndexMap;
use jiff::Timestamp;
use polars::prelude::*;

use crate::Refusal;
use crate::connections::Connection;
use crate::expression::Context;
use crate::flow::place::{Refresh, When};
use crate::flow::{Dataset, Holds};
use crate::learning::ModelManifest;
use crate::project::Project;
use crate::python::Python;
use crate::store::{Manifest, Store};
use crate::transforms::{Frames, Reads, Trained};

pub type Connections = IndexMap<String, Connection>;

#[derive(Clone)]
pub struct Workspace {
    pub project: Arc<Project>,
    pub context: Context,
    pub connections: Arc<Connections>,
    pub store: Store,
    pub python: Arc<dyn Python>,
    /// Dataset to the fingerprint of its current snapshot: the pointers of the environment.
    pub current: HashMap<String, String>,
    /// Dataset to the fingerprint that the plan gives it.
    pub planned: HashMap<String, String>,
    /// Rows that are read of each source. `None` reads everything.
    pub limit: Option<u32>,
    /// Whether the rows are only looked at.
    pub preview: bool,
}

impl Workspace {
    pub fn new(project: Arc<Project>, context: Context, store: Store, python: Arc<dyn Python>) -> Self {
        // Without optimizations, the functions of Polars that call themselves need far more of the stack.
        #[cfg(debug_assertions)]
        {
            recursive::set_minimum_stack_size(1024 * 1024);
            recursive::set_stack_allocation_size(16 * 1024 * 1024);
        }

        Self {
            project,
            context,
            connections: Arc::default(),
            store,
            python,
            current: HashMap::new(),
            planned: HashMap::new(),
            limit: None,
            preview: false,
        }
    }

    /// The same workspace, reading the snapshots of a plan.
    #[must_use]
    pub fn under(&self, planned: HashMap<String, String>) -> Self {
        Self {
            planned,
            ..self.clone()
        }
    }

    /// The current snapshot, which may be older than the definitions.
    pub fn snapshot(&self, dataset: &str) -> Result<Option<Arc<Manifest>>, Refusal> {
        self.current
            .get(dataset)
            .map_or(Ok(None), |fingerprint| self.store.manifest(dataset, fingerprint))
    }

    /// The snapshot that fits the definitions, if it was built.
    pub fn snapshot_planned(&self, dataset: &str) -> Result<Option<Arc<Manifest>>, Refusal> {
        self.planned
            .get(dataset)
            .map_or(Ok(None), |fingerprint| self.store.manifest(dataset, fingerprint))
    }

    pub fn connection(&self, dataset: &Dataset) -> Result<&Connection, Refusal> {
        let name = dataset.place.connection.as_deref().unwrap_or_default();

        self.connections.get(name).ok_or_else(|| {
            let message = format!("Connection {name} has no binding in {}", self.context.environment);

            Refusal::new(message).at("connection").with_code("no_binding")
        })
    }

    /// The rows of a dataset as they are in its connection, or as they were typed in.
    pub fn scan(&self, dataset: &Dataset) -> Result<LazyFrame, Refusal> {
        match &dataset.values {
            Some(values) => Ok(values.frame()?),
            None => self
                .connection(dataset)?
                .scan(&dataset.place.filled(&self.context)?, &*self.python),
        }
    }

    /// Writes rows to the connection of a dataset.
    pub fn sink(&self, frame: LazyFrame, dataset: &Dataset) -> Result<(), Refusal> {
        self.connection(dataset)?
            .sink(frame, &dataset.place.filled(&self.context)?, &*self.python)
    }

    /// What a fingerprint knows about the rows behind a dataset that is read.
    pub fn state(&self, dataset: &Dataset, now: Timestamp) -> Result<String, Refusal> {
        if dataset.values.is_some() {
            return Ok(String::new());
        }

        let connection = self.connection(dataset)?;
        let known = connection.state(&dataset.place.filled(&self.context)?, &*self.python)?;
        let identity = connection.identity();

        if !known.is_empty() {
            return Ok(format!("{identity}|{known}"));
        }

        Ok(match &dataset.place.refresh {
            Refresh::When(When::Never) => identity,
            Refresh::When(When::Always) => format!("{identity}|{now}"),
            Refresh::Every(interval) => {
                format!(
                    "{identity}|{interval}:{}",
                    now.as_second().div_euclid(interval.seconds())
                )
            }
        })
    }

    /// The rows of a dataset: a scan of its snapshot or of its connection, or the plan of what writes it.
    pub fn frame(&self, dataset: &str) -> Result<LazyFrame, Refusal> {
        let manifest = if self.project.stored(dataset) {
            self.snapshot_planned(dataset)?
        } else {
            None
        };

        if let Some(manifest) = manifest.filter(|manifest| manifest.output.is_some()) {
            return Ok(self.cut(self.store.scan(&manifest)?));
        }

        let Some((name, port)) = self.project.origin(dataset) else {
            let dataset = self
                .project
                .datasets()
                .get(dataset)
                .ok_or_else(|| Refusal::new(format!("No dataset {dataset}")))?;

            return Ok(self.cut(self.scan(dataset)?));
        };
        let transform = &self.project.transforms()[name];

        if !transform.is_plan() {
            return Err(Refusal::new(format!("{dataset} has not been built yet")).with_code("not_built"));
        }

        let mut frames = transform.compile(&self.reads(name)?)?;

        frames
            .shift_remove(port)
            .ok_or_else(|| Refusal::new(format!("{name} gives no output {port}")))
    }

    fn cut(&self, frame: LazyFrame) -> LazyFrame {
        match self.limit {
            Some(limit) => frame.limit(limit),
            None => frame,
        }
    }

    /// What a transform reads: tables by port, and the models with what is known about them.
    pub fn reads(&self, name: &str) -> Result<Reads<'_>, Refusal> {
        let (mut frames, mut models) = (Frames::new(), IndexMap::new());

        for (port, dataset) in self.project.transforms()[name].inputs() {
            // What a Python function returns is known for sure only once it ran.
            let trained = self
                .snapshot_planned(dataset)?
                .is_some_and(|manifest| manifest.model.is_some());

            if self.project.holds(dataset) == Holds::Model || trained {
                models.insert(port.clone(), self.model(dataset)?);
            } else {
                frames.insert(port.clone(), self.frame(dataset)?);
            }
        }

        Ok(Reads {
            context: &self.context,
            frames,
            models,
            python: &*self.python,
            tags: IndexMap::new(),
        })
    }

    pub fn model(&self, dataset: &str) -> Result<Trained, Refusal> {
        // A preview with an unsaved change upstream still shows the current model.
        let manifest = match self.snapshot_planned(dataset)? {
            None if self.preview => self.snapshot(dataset)?,
            found => found,
        };
        let model: Option<(Arc<Manifest>, ModelManifest)> = manifest.and_then(|manifest| {
            let model = manifest.model.clone()?;
            Some((manifest, model))
        });
        let (manifest, model) = model.ok_or_else(|| {
            Refusal::new(format!("The model {dataset} has not been trained yet")).with_code("not_built")
        })?;

        Ok(Trained {
            manifest: model,
            metrics: manifest.metrics.clone(),
            sample: self.store.sample(&manifest)?,
        })
    }
}
