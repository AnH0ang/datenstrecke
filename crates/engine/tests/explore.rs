//! Charts, relations, pages, previews and suggestions are the ones of the Python engine, in `golden/explore.json`.

use std::sync::Arc;

use datenstrecke_engine::expression::{Context, Scalar};
use datenstrecke_engine::flow::Files;
use datenstrecke_engine::python::Absent;
use datenstrecke_engine::storage::Storage;
use datenstrecke_engine::store::Store;
use datenstrecke_engine::workspace::Workspace;
use datenstrecke_engine::{explore, preview, profile, project, types};
use indexmap::IndexMap;
use polars::prelude::*;
use serde::Deserialize;
use serde_json::{Value, json};

#[derive(Deserialize)]
struct Golden {
    files: Files,
    questions: Vec<Value>,
    previews: Vec<Value>,
    profile: Value,
}

fn table(mut frame: DataFrame) -> Value {
    let mut written = Vec::new();
    let schema: IndexMap<_, _> = frame
        .schema()
        .iter()
        .map(|(name, kind)| (name.to_string(), types::name(kind)))
        .collect();
    JsonWriter::new(&mut written)
        .with_json_format(JsonFormat::Json)
        .finish(&mut frame)
        .unwrap();

    json!({ "schema": schema, "rows": serde_json::from_slice::<Value>(&written).unwrap() })
}

/// Where two answers differ. Numbers may differ in the last digits, and points and relations have no order.
fn difference(place: &str, wanted: &Value, found: &Value) -> Option<String> {
    let differs = || Some(format!("{place}: wants {} gives {}", short(wanted), short(found)));

    match (wanted, found) {
        (Value::Number(one), Value::Number(other)) => {
            let (one, other) = (one.as_f64().unwrap(), other.as_f64().unwrap());
            if (one - other).abs() <= 1e-9 * one.abs().max(1.0) {
                None
            } else {
                differs()
            }
        }
        (Value::Array(one), Value::Array(other)) if one.len() == other.len() => {
            let ordered = |items: &[Value]| {
                let mut items = items.to_vec();
                if place.ends_with("points") {
                    items.sort_by_key(|item| {
                        format!(
                            "{} {} {:.6}",
                            item["x"],
                            item["series"],
                            item["y"].as_f64().unwrap_or(-1.0)
                        )
                    });
                }
                items
            };
            let (one, other) = (ordered(one), ordered(other));
            one.iter()
                .zip(&other)
                .enumerate()
                .find_map(|(index, (one, other))| difference(&format!("{place}.{index}"), one, other))
        }
        (Value::Object(one), Value::Object(other)) => one
            .iter()
            .find_map(|(key, value)| {
                difference(&format!("{place}.{key}"), value, other.get(key).unwrap_or(&Value::Null))
            })
            .or_else(|| {
                other
                    .keys()
                    .find(|key| !one.contains_key(*key))
                    .map(|key| format!("{place} also has {key}"))
            }),
        _ if wanted == found => None,
        _ => differs(),
    }
}

fn short(value: &Value) -> String {
    value.to_string().chars().take(300).collect()
}

#[test]
fn questions_have_the_answers_of_before() {
    let golden: Golden = serde_json::from_str(include_str!("golden/explore.json")).unwrap();
    let project = Arc::new(project::Project::load(Arc::new(golden.files)));
    assert_eq!(project.errors().count(), 0, "{:?}", project.diagnostics);
    let context = Context {
        run_date: "2026-12-28".into(),
        environment: "dev".into(),
        params: IndexMap::from([("least".into(), Scalar::Integer(3))]),
    };
    let folder = tempfile::tempdir().unwrap();
    let workspace = Workspace::new(
        project,
        context,
        Store::new(Storage::disk(folder.path())),
        Arc::new(Absent),
    );
    let mut wrong = Vec::new();

    for case in &golden.questions {
        let question: explore::Exploration = serde_json::from_value(case["question"].clone()).unwrap();
        let mut found = match question.explore(&workspace) {
            Ok(found) => {
                let mut answer = json!({ "answer": found.answer, "datasets": question.datasets(&workspace) });
                if let Some(rows) = found.rows {
                    answer["rows"] = table(rows);
                }
                answer
            }
            Err(error) => json!({ "error": error.message }),
        };
        found["question"] = case["question"].clone();
        wrong.extend(difference("", case, &found).map(|text| format!("{}\n    {text}", case["question"])));
    }

    for case in &golden.previews {
        let request: preview::PreviewRequest = serde_json::from_value(case["request"].clone()).unwrap();
        let mut found = match preview::read(&workspace, &request) {
            Ok((rows, answer)) => json!({ "answer": answer, "rows": table(rows) }),
            Err(error) => json!({ "error": error.message }),
        };
        found["request"] = case["request"].clone();
        wrong.extend(difference("", case, &found).map(|text| format!("{}\n    {text}", case["request"])));
    }

    let request = preview::PreviewRequest {
        node: "t".into(),
        ..Default::default()
    };
    let found = serde_json::to_value(profile::read(&workspace, &request).unwrap()).unwrap();

    for (one, other) in golden.profile["columns"]
        .as_array()
        .unwrap()
        .iter()
        .zip(found["columns"].as_array().unwrap())
    {
        wrong.extend(difference(one["name"].as_str().unwrap(), one, other));
    }

    assert!(
        wrong.is_empty(),
        "{} answers differ:\n{}",
        wrong.len(),
        wrong.join("\n")
    );
}
