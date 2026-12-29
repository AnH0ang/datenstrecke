//! A project as a graph: datasets, and the transforms that read and write them.

mod diagnostic;
mod graph;
mod load;
mod wiring;

use std::sync::Arc;

use indexmap::{IndexMap, IndexSet};

pub use diagnostic::{Diagnostic, Severity};
use graph::Graph;

use crate::Refusal;
use crate::document::Document;
use crate::flow::{Dataset, Files, Holds, Manifest, Note};
use crate::hashing::digest;
use crate::python::Functions;
use crate::transforms::{Signature, Transform};

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Section {
    Datasets,
    Transforms,
}

impl Section {
    pub const fn name(self) -> &'static str {
        match self {
            Self::Datasets => "datasets",
            Self::Transforms => "transforms",
        }
    }
}

/// Where a node is written down.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Entry {
    pub file: String,
    pub section: Section,
}

/// What stands in the files, node by node.
#[derive(Clone, Debug, Default)]
struct Definitions {
    /// Every dataset: the ones with an entry, and the ones that only the outputs of a transform name.
    datasets: IndexMap<String, Dataset>,
    transforms: IndexMap<String, Transform>,
}

/// A project that was read once, and does not change any more.
#[derive(Clone, Debug)]
pub struct Project {
    pub files: Arc<Files>,
    pub manifest: Option<Manifest>,
    definitions: Definitions,
    /// Queries with a broken op, up to that op. They are no part of the graph, and only show what reaches the error.
    begun: IndexMap<String, Transform>,
    /// The notes of each flow file, by name.
    pub notes: IndexMap<String, IndexMap<String, Note>>,
    /// Every name with an entry, also a broken one.
    pub entries: IndexMap<String, Entry>,
    documents: IndexMap<String, Arc<Document>>,
    pub diagnostics: Vec<Diagnostic>,
    functions: Arc<Functions>,
    graph: Graph,
}

impl Project {
    /// Parses and validates every file. Problems become diagnostics, and what is valid still forms a graph.
    pub fn load(files: Arc<Files>) -> Self {
        load::project(files)
    }

    pub const fn datasets(&self) -> &IndexMap<String, Dataset> {
        &self.definitions.datasets
    }

    pub const fn transforms(&self) -> &IndexMap<String, Transform> {
        &self.definitions.transforms
    }

    pub const fn begun(&self) -> &IndexMap<String, Transform> {
        &self.begun
    }

    /// The Python functions of the project, by reference.
    pub fn functions(&self) -> &Functions {
        &self.functions
    }

    /// The code that stands in flow files, in the place of a file of its own.
    pub fn scripts(&self) -> impl Iterator<Item = &str> {
        self.definitions
            .transforms
            .values()
            .chain(self.begun.values())
            .filter_map(Transform::script)
    }

    pub fn errors(&self) -> impl Iterator<Item = &Diagnostic> {
        self.diagnostics.iter().filter(|item| item.is_error())
    }

    /// The project with a begun query in its place.
    #[must_use]
    pub fn resumed(&self, name: &str) -> Self {
        let mut project = self.clone();

        if let Some(query) = self.begun.get(name) {
            for dataset in query.outputs().values() {
                project.definitions.datasets.entry(dataset.clone()).or_default();
            }

            project.definitions.transforms.insert(name.to_owned(), query.clone());
            project.graph = Graph::new(&project.definitions, &project.functions);
        }

        project
    }

    // -------------------------------------------------------------- what a dataset is

    /// The transform that writes a dataset, and through which port. The first writer counts.
    pub fn origin(&self, dataset: &str) -> Option<(&str, &str)> {
        self.graph
            .origins
            .get(dataset)
            .map(|(name, port)| (name.as_str(), port.as_str()))
    }

    /// What a dataset holds, as far as the definitions tell.
    pub fn holds(&self, dataset: &str) -> Holds {
        self.graph.holds.get(dataset).copied().unwrap_or_default()
    }

    pub fn signature(&self, transform: &str) -> Option<&Signature> {
        self.graph.signatures.get(transform)
    }

    /// Whether a dataset keeps a snapshot.
    pub fn stored(&self, dataset: &str) -> bool {
        let Some(spec) = self.datasets().get(dataset) else {
            return false;
        };
        let Some((writer, _)) = self.origin(dataset) else {
            // Files are scanned in place. A database is read once per build, so every reader sees the same rows.
            return spec
                .stored
                .unwrap_or(spec.place.path.is_none() && spec.values.is_none());
        };
        // Only a plan can be read through. What runs, a model and what lives outside the store are kept.
        let plan = self.transforms()[writer].is_plan() && self.holds(dataset) == Holds::Table;

        spec.stored != Some(false) || spec.external() || !plan
    }

    // -------------------------------------------------------------- the graph of steps

    /// The step that brings a dataset up to date: the transform that writes it, or its own read.
    pub fn step_of<'a>(&'a self, dataset: &'a str) -> &'a str {
        self.origin(dataset).map_or(dataset, |(writer, _)| writer)
    }

    /// The datasets of a step.
    pub fn outputs<'a>(&'a self, step: &'a str) -> Vec<&'a str> {
        self.transforms().get(step).map_or_else(
            || vec![step],
            |transform| transform.outputs().values().map(String::as_str).collect(),
        )
    }

    /// The type of a transform, or `input` for a dataset that is read from its connection.
    pub fn type_of(&self, step: &str) -> &'static str {
        self.transforms().get(step).map_or("input", Transform::tag)
    }

    pub fn explicit(&self, step: &str) -> bool {
        self.transforms().get(step).is_some_and(Transform::explicit)
    }

    pub fn enabled(&self, step: &str) -> bool {
        self.transforms()
            .get(step)
            .is_none_or(|transform| transform.shared.enabled)
    }

    /// The steps that a step reads from.
    pub fn upstream(&self, step: &str) -> &[String] {
        self.graph.edges.get(step).map_or(&[], Vec::as_slice)
    }

    /// Every step after the steps it reads from. Empty when some of them read each other.
    pub fn order(&self) -> &[String] {
        self.graph.order.as_deref().unwrap_or_default()
    }

    // -------------------------------------------------------------- the graph of nodes

    pub fn is_node(&self, name: &str) -> bool {
        self.graph.needs.contains_key(name)
    }

    /// What a node comes from: a transform from its inputs, a dataset from its transform.
    pub fn needs(&self, name: &str) -> &[String] {
        self.graph.needs.get(name).map_or(&[], Vec::as_slice)
    }

    /// Everything that a node comes from, datasets and transforms alike.
    pub fn ancestors(&self, name: &str) -> IndexSet<String> {
        graph::reached(name, |node| self.needs(node))
    }

    /// Everything that comes from a node.
    pub fn descendants(&self, name: &str) -> IndexSet<String> {
        graph::reached(name, |node| self.graph.readers.get(node).map_or(&[], Vec::as_slice))
    }

    // -------------------------------------------------------------- where things are written

    pub fn lock_hash(&self) -> String {
        digest(self.files.get("uv.lock").map_or("", String::as_str), 8)
    }

    pub fn file_of(&self, node: &str) -> &str {
        match (self.entries.get(node), self.origin(node)) {
            (Some(entry), _) => &entry.file,
            (None, Some((writer, _))) => self.file_of(writer),
            (None, None) => "",
        }
    }

    pub fn has_file(&self, file: &str) -> bool {
        self.documents.contains_key(file)
    }

    /// An error of a node with its file and line. A dataset without an entry points at the output that names it.
    pub fn diagnostic(&self, node: &str, error: &Refusal) -> Diagnostic {
        let path = match (self.entries.get(node), self.origin(node)) {
            (Some(entry), _) => format!("{}.{node}.{}", entry.section.name(), error.field),
            (None, Some((writer, port))) => format!("transforms.{writer}.outputs.{port}"),
            (None, None) => String::new(),
        };
        let file = self.file_of(node).to_owned();
        let line = self.documents.get(&file).map_or(1, |document| document.place(&path).0);

        Diagnostic {
            file,
            line,
            node: Some(node.to_owned()),
            field: error.field.clone(),
            ..Diagnostic::new(&error.message).with_code(error.code)
        }
    }

    /// An error of a file that belongs to no node.
    fn diagnostic_in(&self, file: &str, error: &Refusal) -> Diagnostic {
        let (line, field) = self
            .documents
            .get(file)
            .map_or((1, String::new()), |document| document.place(&error.field));

        Diagnostic {
            file: file.to_owned(),
            line,
            field,
            ..Diagnostic::new(&error.message).with_code(error.code)
        }
    }
}
