//! Files to graph.

use std::sync::Arc;

use indexmap::IndexMap;
use regex::Regex;
use serde_json::{Map, Value};
use std::sync::LazyLock;

use super::{Definitions, Diagnostic, Entry, Graph, Project, Section, wiring};
use crate::document::Document;
use crate::flow::{Dataset, Files, MANIFEST, Manifest, Note, flow_files};
use crate::ops::fields::NAME;
use crate::python;
use crate::transforms::Transform;
use crate::{Refusal, shape};

pub fn project(files: Arc<Files>) -> Project {
    let functions = Arc::new(python::describe(&files));
    let mut project = Project {
        files: Arc::clone(&files),
        manifest: None,
        definitions: Definitions::default(),
        begun: IndexMap::new(),
        notes: IndexMap::new(),
        entries: IndexMap::new(),
        documents: IndexMap::new(),
        diagnostics: Vec::new(),
        functions,
        graph: Graph::default(),
    };

    if !files.contains_key(MANIFEST) {
        project
            .diagnostics
            .push(Diagnostic::new(format!("The project has no {MANIFEST}")).with_code("no_manifest"));
    }

    for file in files
        .contains_key(MANIFEST)
        .then_some(MANIFEST)
        .into_iter()
        .chain(flow_files(&files))
    {
        match Document::parse(&files[file]) {
            Ok(document) => {
                let value = document.value();
                project.documents.insert(file.to_owned(), Arc::new(document));

                if file == MANIFEST {
                    manifest(&mut project, &value);
                } else {
                    flow(&mut project, file, value);
                }
            }
            Err(error) => project.diagnostics.push(Diagnostic {
                file: file.to_owned(),
                line: error.line,
                ..Diagnostic::new(error.message).with_code("syntax")
            }),
        }
    }

    // A dataset exists as soon as an output names it. One with a broken entry keeps its place in the graph.
    let written: Vec<_> = project
        .transforms()
        .values()
        .flat_map(|transform| transform.outputs().values().cloned())
        .collect();

    for name in written {
        if !project.definitions.transforms.contains_key(&name) {
            project.definitions.datasets.entry(name).or_default();
        }
    }

    project.graph = Graph::new(&project.definitions, &project.functions);
    let found = wiring::diagnostics(&project);
    project.diagnostics.extend(found);

    project
}

fn manifest(project: &mut Project, value: &Value) {
    let found = match shape::read::<Manifest>(value) {
        Ok(manifest) => {
            let problems = manifest.problems();
            project.manifest = Some(manifest);
            problems
        }
        Err(errors) => errors,
    };

    for error in found {
        let error = match (error.field.as_str(), &value["version"]) {
            ("version", version) if !version.is_null() => Refusal {
                message: format!(
                    "Format version {version} is not supported. Version 2 has `datasets` and `transforms` in the place \
                     of `nodes`"
                ),
                ..error
            },
            _ => error,
        };
        let diagnostic = project.diagnostic_in(MANIFEST, &error);
        project.diagnostics.push(diagnostic);
    }
}

/// Adds the nodes of a flow file. What is broken is reported and left out, and the rest still counts.
fn flow(project: &mut Project, file: &str, value: Value) {
    let Value::Object(sections) = value else { return };
    let mut notes = IndexMap::new();

    for (key, value) in sections {
        match (key.as_str(), value) {
            (_, Value::Null) | ("description", Value::String(_)) => {}
            ("datasets", Value::Object(entries)) => {
                for (name, value) in named(project, file, Section::Datasets, entries) {
                    let value = if value.is_null() {
                        Value::Object(Map::new())
                    } else {
                        value
                    };

                    if let Some(dataset) = node::<Dataset>(project, file, &name, Section::Datasets, &value) {
                        project.definitions.datasets.insert(name, dataset);
                    }
                }
            }
            ("transforms", Value::Object(entries)) => {
                for (name, value) in named(project, file, Section::Transforms, entries) {
                    if let Some(transform) = node::<Transform>(project, file, &name, Section::Transforms, &value) {
                        project.definitions.transforms.insert(name, transform);
                    }
                }
            }
            ("notes", Value::Object(entries)) => {
                for (name, value) in entries {
                    match shape::read::<Note>(&value) {
                        Ok(note) => _ = notes.insert(name, note),
                        Err(errors) => {
                            for error in errors {
                                let field = format!("notes.{name}.{}", error.field);
                                refuse(project, file, &error.at(field));
                            }
                        }
                    }
                }
            }
            ("datasets" | "transforms" | "notes", _) => {
                refuse(
                    project,
                    file,
                    &Refusal::new(format!("{key} must be a mapping")).at(&key),
                );
            }
            ("description", _) => refuse(project, file, &Refusal::new("description must be a text").at(&key)),
            ("nodes" | "data", _) => {
                let message = format!("Format version 2 has `datasets` and `transforms` in the place of `{key}`");
                refuse(project, file, &Refusal::new(message).at(&key));
            }
            _ => refuse(
                project,
                file,
                &Refusal::new(format!("Unknown field {key}"))
                    .at(&key)
                    .with_code("extra_forbidden"),
            ),
        }
    }

    project.notes.insert(file.to_owned(), notes);
}

fn refuse(project: &mut Project, file: &str, error: &Refusal) {
    let diagnostic = project.diagnostic_in(file, error);
    project.diagnostics.push(diagnostic);
}

/// The entries of a section whose name is free and valid.
fn named(project: &mut Project, file: &str, section: Section, entries: Map<String, Value>) -> Vec<(String, Value)> {
    static VALID: LazyLock<Regex> = LazyLock::new(|| Regex::new(NAME).expect("the pattern is fixed"));
    let mut found = Vec::with_capacity(entries.len());

    for (name, value) in entries {
        let place = format!("{}.{name}", section.name());

        if !VALID.is_match(&name) {
            let message = format!("{name} is not a valid name. Use lower-case letters, digits and _");
            let line = project.documents[file].place(&place).0;
            project.diagnostics.push(Diagnostic {
                file: file.to_owned(),
                node: Some(name),
                line,
                ..Diagnostic::new(message).with_code("string_pattern_mismatch")
            });
        } else if let Some(taken) = project.entries.get(&name) {
            let message = format!("The name {name} is already used in {}", taken.file);
            let line = project.documents[file].place(&place).0;
            project.diagnostics.push(Diagnostic {
                file: file.to_owned(),
                node: Some(name),
                line,
                ..Diagnostic::new(message).with_code("duplicate")
            });
        } else {
            project.entries.insert(
                name.clone(),
                Entry {
                    file: file.to_owned(),
                    section,
                },
            );
            found.push((name, value));
        }
    }

    found
}

/// A node of a flow. Its errors carry its name.
fn node<T: Node>(project: &mut Project, file: &str, name: &str, section: Section, value: &Value) -> Option<T> {
    let errors = match shape::read::<T>(value) {
        Ok(node) => match node.problem() {
            None => return Some(node),
            Some(problem) => vec![problem],
        },
        Err(errors) => errors,
    };

    if let Some(query) = begun(section, value, &errors) {
        project.begun.insert(name.to_owned(), query);
    }

    for error in errors {
        let (line, shown) = project.documents[file].place(&format!("{}.{name}.{}", section.name(), error.field));
        let field = shown.splitn(3, '.').nth(2).unwrap_or_default().to_owned();
        project.diagnostics.push(Diagnostic {
            file: file.to_owned(),
            node: Some(name.to_owned()),
            field: if field.is_empty() { error.field } else { field },
            line,
            ..Diagnostic::new(error.message).with_code(error.code)
        });
    }

    None
}

trait Node: serde::de::DeserializeOwned + schemars::JsonSchema + 'static {
    /// What the shape alone does not say.
    fn problem(&self) -> Option<Refusal>;
}

impl Node for Dataset {
    fn problem(&self) -> Option<Refusal> {
        let checks = self.checks.iter().enumerate().find_map(|(index, check)| {
            let error = check.problem()?;
            let field = format!("checks.{index}.{}", error.field);

            Some(error.at(field))
        });

        Self::problem(self).or(checks)
    }
}

impl Node for Transform {
    fn problem(&self) -> Option<Refusal> {
        None
    }
}

/// A query that has errors only in its ops, up to the first broken one.
fn begun(section: Section, value: &Value, errors: &[Refusal]) -> Option<Transform> {
    if section != Section::Transforms || value["type"] != "query" {
        return None;
    }

    let places = errors.iter().map(|error| {
        error
            .field
            .strip_prefix("ops.")?
            .split('.')
            .next()?
            .parse::<usize>()
            .ok()
    });
    let first = places.collect::<Option<Vec<_>>>()?.into_iter().min()?;
    let mut value = value.clone();
    value["ops"].as_array_mut()?.truncate(first);

    Transform::parse(&value).ok()
}
