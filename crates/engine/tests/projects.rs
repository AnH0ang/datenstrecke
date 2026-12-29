//! Whole projects are understood as the Python engine understood them. Its answers are in `golden/projects.json`.

use std::sync::Arc;

use datenstrecke_engine::flow::Files;
use datenstrecke_engine::project::Project;
use indexmap::IndexMap;
use serde::Deserialize;
use serde_json::{Value, json};

#[derive(Deserialize)]
struct Case {
    files: Files,
    diagnostics: Vec<Value>,
    begun: IndexMap<String, usize>,
    datasets: IndexMap<String, Value>,
    order: Vec<String>,
    edges: IndexMap<String, Vec<String>>,
    steps: IndexMap<String, Value>,
}

#[test]
fn a_project_is_understood_as_before() {
    let cases: IndexMap<String, Case> = serde_json::from_str(include_str!("golden/projects.json")).unwrap();
    let mut wrong = Vec::new();

    for (name, case) in cases {
        let project = Project::load(Arc::new(case.files));
        let mut differs = |what: &str, wants: String, gives: String| {
            if wants != gives {
                wrong.push(format!("== {name}: {what}\n   wants {wants}\n   gives {gives}"));
            }
        };
        let place = |item: &Value| {
            let mut line = format!("{}:{} {} {}", item["file"], item["line"], item["node"], item["field"]);
            line.push_str(&format!(" {} {}", item["severity"], item["message"]));
            line
        };
        let sorted = |mut lines: Vec<String>| {
            lines.sort_unstable();
            lines.join("\n         ")
        };
        let found = project
            .diagnostics
            .iter()
            .map(|item| place(&serde_json::to_value(item).unwrap()))
            .collect();
        differs(
            "diagnostics",
            sorted(case.diagnostics.iter().map(place).collect()),
            sorted(found),
        );

        let begun = project
            .begun()
            .iter()
            .map(|(name, query)| (name.clone(), query.definition()["ops"].as_array().unwrap().len()));
        differs(
            "begun",
            format!("{:?}", case.begun),
            format!("{:?}", begun.collect::<IndexMap<_, _>>()),
        );

        if !case.order.is_empty() {
            let datasets = project.datasets().keys().map(|name| {
                (
                    name.clone(),
                    json!({ "kind": project.holds(name).name(), "stored": project.stored(name) }),
                )
            });
            let mut wanted = case.datasets.clone();
            wanted.sort_unstable_keys();
            let mut datasets: IndexMap<_, _> = datasets.collect();
            datasets.sort_unstable_keys();
            differs("datasets", format!("{wanted:?}"), format!("{datasets:?}"));

            for (step, needs) in &case.edges {
                differs(
                    &format!("needs of {step}"),
                    format!("{needs:?}"),
                    format!("{:?}", project.upstream(step)),
                );
            }

            // Steps that do not depend on each other may stand in another order.
            let (mut wanted, mut order) = (case.order.clone(), project.order().to_vec());
            wanted.sort_unstable();
            order.sort_unstable();
            differs("order", format!("{wanted:?}"), format!("{order:?}"));
        }

        differs(
            "steps",
            format!("{:?}", case.steps.keys().collect::<Vec<_>>()),
            format!("{:?}", project.functions().keys().collect::<Vec<_>>()),
        );

        for (reference, wanted) in &case.steps {
            let found = serde_json::to_value(&project.functions()[reference]).unwrap();
            differs(reference, wanted.to_string(), found.to_string());
        }
    }

    assert!(wrong.is_empty(), "{} differ:\n{}", wrong.len(), wrong.join("\n"));
}
