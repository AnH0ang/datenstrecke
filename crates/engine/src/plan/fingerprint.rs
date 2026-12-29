//! Everything that decides what a step writes, as one short hash.

use indexmap::IndexMap;
use jiff::Timestamp;
use serde_json::{Map, Value, json};

use crate::Refusal;
use crate::expression::variables_in;
use crate::hashing::digest;
use crate::store::Parts;
use crate::workspace::Workspace;

/// Raise the number when the engine starts to compute different data from the same definition.
const VERSION: u32 = 3;

/// The parts, kept so that a change can be named. `inputs` are the fingerprints of the datasets that are read, and
/// `source` is the state of a dataset that is read from its connection.
pub fn parts_of(
    workspace: &Workspace,
    name: &str,
    inputs: IndexMap<String, String>,
    source: Option<&String>,
) -> Result<Parts, Refusal> {
    let project = &workspace.project;
    let (definition, mut parts) = match project.transforms().get(name) {
        None => {
            let dataset = &project.datasets()[name];
            let definition = match &dataset.values {
                Some(values) => json!(values),
                None => json!(dataset.place),
            };

            (
                definition,
                Parts {
                    source: source.map(|source| short(&json!(source))).unwrap_or_default(),
                    ..Parts::default()
                },
            )
        }
        Some(transform) => {
            // A place outside the store is written once per snapshot, so a new place needs a new snapshot.
            let written = transform
                .outputs()
                .values()
                .filter_map(|output| Some((output, project.datasets().get(output)?)));
            let places: Map<_, _> = written
                .filter(|(_, dataset)| dataset.external())
                .map(|(output, dataset)| (output.clone(), json!(dataset.place)))
                .collect();
            let mut definition = transform.definition();
            definition.insert("places".to_owned(), places.into());
            let code = transform.code_hash(&project.files);
            let lock = if code.is_empty() {
                String::new()
            } else {
                project.lock_hash()
            };

            (
                Value::Object(definition),
                Parts {
                    inputs,
                    code,
                    lock,
                    ..Parts::default()
                },
            )
        }
    };

    for (space, variable) in variables_in(&definition) {
        let value = workspace.context.variable(&space, &variable)?;
        parts.variables.insert(format!("{space}.{variable}"), value.plain());
    }

    parts.definition = short(&definition);

    Ok(parts)
}

pub fn fingerprint_of(parts: &Parts) -> String {
    short(&json!([VERSION, parts]))
}

fn short(value: &Value) -> String {
    digest(&sorted(value).to_string(), 6)
}

/// With the keys in the order of the alphabet, so that the order in a file does not count.
fn sorted(value: &Value) -> Value {
    match value {
        Value::Object(entries) => {
            let mut entries: Vec<_> = entries
                .iter()
                .map(|(key, value)| (key.clone(), sorted(value)))
                .collect();
            entries.sort_unstable_by(|one, other| one.0.cmp(&other.0));

            Value::Object(entries.into_iter().collect())
        }
        Value::Array(items) => items.iter().map(sorted).collect(),
        other => other.clone(),
    }
}

/// The state of every source among the steps, asked for at the same time.
pub fn sources_of<'a>(
    workspace: &Workspace,
    steps: impl Iterator<Item = &'a String>,
    now: Timestamp,
) -> Result<IndexMap<String, String>, Refusal> {
    use rayon::prelude::*;

    let datasets: Vec<_> = steps
        .filter(|name| !workspace.project.transforms().contains_key(*name))
        .collect();

    datasets
        .into_par_iter()
        .map(|name| Ok((name.clone(), workspace.state(&workspace.project.datasets()[name], now)?)))
        .collect::<Result<Vec<_>, _>>()
        .map(|found| found.into_iter().collect())
}
