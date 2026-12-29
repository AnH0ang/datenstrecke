//! The format of a flow, in pieces that a language model can ask for.

use std::collections::BTreeSet;
use std::sync::LazyLock;

use datenstrecke_engine::schema;
use serde_json::{Map, Value};

use crate::support::Problem;

/// Parts that are nothing but a choice of other parts.
const CHOICES: [&str; 3] = ["Transform", "Op", "Check"];

static KNOWN: LazyLock<Map<String, Value>> = LazyLock::new(|| match schema::flow()["$defs"].take() {
    Value::Object(parts) => parts,
    _ => Map::new(),
});

/// Datasets and all transforms, ops and checks, one per line, with their names in a flow and what they do.
pub fn overview() -> String {
    let mut names = vec!["Dataset"];

    for choice in CHOICES {
        references(&KNOWN[choice], &mut names);
    }

    names.into_iter().map(line).collect()
}

fn line(name: &str) -> String {
    let part = &KNOWN[name];
    let key = part["properties"]["type"]["const"]
        .as_str()
        .or_else(|| part["required"][0].as_str());
    // An op or a check is a field with the settings, and those say what it does...
    let settings = key.and_then(|key| target(&part["properties"][key]));
    let description = [Some(part), settings]
        .into_iter()
        .flatten()
        .find_map(|part| part["description"].as_str())
        .unwrap_or_default();
    let words: Vec<_> = description.split_whitespace().collect();
    let key = key.map_or_default(|key| format!(" (`{key}`)"));

    format!("- {name}{key}: {}\n", words.join(" "))
}

fn target(field: &Value) -> Option<&'static Value> {
    KNOWN.get(field["$ref"].as_str()?.rsplit('/').next()?)
}

/// The JSON Schema of some parts, and of what they refer to.
pub fn parts(names: &[String]) -> Result<String, Problem> {
    let unknown: BTreeSet<_> = names
        .iter()
        .filter(|name| !KNOWN.contains_key(*name))
        .map(String::as_str)
        .collect();

    if !unknown.is_empty() {
        let unknown: Vec<_> = unknown.into_iter().collect();
        return Err(Problem::new("unknown_part", format!("No part {}", unknown.join(", "))));
    }

    let mut found = Map::new();
    let mut waiting: Vec<&str> = names.iter().rev().map(String::as_str).collect();

    while let Some(name) = waiting.pop() {
        if let Some(part) = KNOWN.get(name).filter(|_| !found.contains_key(name)) {
            found.insert(name.to_owned(), part.clone());

            // A query refers to all ops. They are in the overview, and most of them are not needed...
            if !CHOICES.contains(&name) {
                references(part, &mut waiting);
            }
        }
    }

    Ok(Value::Object(found).to_string())
}

fn references<'a>(part: &'a Value, found: &mut Vec<&'a str>) {
    match part {
        Value::Object(fields) => {
            if let Some(address) = fields.get("$ref").and_then(Value::as_str) {
                found.extend(address.rsplit('/').next());
            }

            fields.values().for_each(|field| references(field, found));
        }
        Value::Array(items) => items.iter().for_each(|item| references(item, found)),
        _ => {}
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn read(name: &str) -> Map<String, Value> {
        serde_json::from_str(&parts(&[name.to_owned()]).unwrap()).unwrap()
    }

    #[test]
    fn the_parts_come_with_what_they_refer_to() {
        assert!(read("GroupByOp").contains_key("GroupBy"));
        // A query refers to every op, which would be most of the schema.
        assert!(read("QueryTransform").contains_key("Op"));
        assert!(!read("QueryTransform").contains_key("GroupByOp"));
    }

    #[test]
    fn unknown_parts_are_named() {
        let problem = parts(&["QueryTransform".to_owned(), "Nope".to_owned()]).unwrap_err();

        assert_eq!(problem.reason().message, "No part Nope");
    }

    #[test]
    fn the_overview_says_what_each_part_does() {
        let overview = overview();

        assert!(overview.contains("- Dataset: One dataset."));
        assert!(overview.contains("- UniqueTransform (`unique`): Keeps one row per key.\n"));
        assert!(overview.contains("- UniqueOp (`unique`): Keeps one row per key.\n"));
        assert!(overview.contains("- UniqueCheck (`unique`): The listed columns identify each row.\n"));
        assert!(!overview.contains("): \n"), "{overview}");
    }
}
