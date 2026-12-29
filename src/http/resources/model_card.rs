//! The card of one version as Markdown, to be kept beside a decision or handed to somebody outside.

use datenstrecke_engine::learning::metrics;
use datenstrecke_engine::numbers::general;
use indexmap::{IndexMap, IndexSet};
use serde_json::Value;

use super::CardResource;
use crate::models::{CheckStatus, Project};
use crate::queries::{Version, spelled};

/// `report` is the one of the newest evaluation, or null.
pub fn markdown(project: &Project, version: &Version, card: &CardResource, report: &Value) -> String {
    let (model, note) = (&version.recorded.model, version.snapshot.note.as_ref());
    let unwritten = |text: &str, nobody: &str| if text.is_empty() { nobody } else { text }.to_owned();
    let mut text = format!("# {}, version {}\n\n", version.snapshot.node, model.version);
    let mut add = |title: &str, body: String| {
        // Nothing at all when there is nothing to say.
        if !body.is_empty() {
            text.extend(["## ", title, "\n\n", &body, "\n\n"]);
        }
    };

    add("Purpose", unwritten(&card.purpose, "Nobody has written it down yet."));
    add(
        "Limitations",
        unwritten(&card.limitations, "Nobody has written them down yet."),
    );
    add("Facts", table(&["What", "Value"], facts(project, version, card)));
    add(
        "Parameters",
        table(
            &["Name", "Value"],
            model
                .params
                .iter()
                .map(|(name, value)| vec![name.clone(), shown(value)]),
        ),
    );
    add("Metrics", measured(version));
    evaluated(report, &mut add);
    add(
        "Warnings",
        list(version.recorded.warnings.iter().map(|warning| warning.message.clone())),
    );
    add(
        "Checks",
        list(version.checks.iter().map(|check| {
            let status = match check.status {
                CheckStatus::Passed => "passed",
                CheckStatus::Failed => "failed",
                CheckStatus::Waiting => "waiting",
            };

            format!("{}: {status}. {}", check.label, check.detail)
                .trim_end()
                .to_owned()
        })),
    );
    add("Notes", note.map(|note| note.text.clone()).unwrap_or_default());

    text.trim_end().to_owned() + "\n"
}

fn facts(project: &Project, version: &Version, card: &CardResource) -> Vec<Vec<String>> {
    let (snapshot, model) = (&version.snapshot, &version.recorded.model);
    let tags = snapshot.note.as_ref().map(|note| note.tags.join(", "));

    [
        ("Project", project.slug.clone()),
        ("Predicts", format!("{}, a {}", model.spec.target, model.task)),
        ("Classes", version.classes().join(", ")),
        ("Made of", version.estimators().join(", ")),
        ("Features", model.spec.features.join(", ")),
        ("Trained on", model.trained_on.clone()),
        (
            "Trained at",
            snapshot.built_at.strftime("%Y-%m-%d %H:%M UTC").to_string(),
        ),
        ("Commit", snapshot.commit.clone()),
        ("Lockfile", model.lock.clone()),
        ("Used in", version.environments.join(", ")),
        ("Tags", tags.unwrap_or_default()),
        ("Contact", card.contact.clone()),
    ]
    .into_iter()
    .filter(|(_, value)| !value.is_empty())
    .map(|(name, value)| vec![name.to_owned(), value])
    .collect()
}

/// The metrics of the training beside those of the newest evaluations.
fn measured(version: &Version) -> String {
    let evaluations = || version.evaluations.iter().take(3);
    let sources = || std::iter::once(&version.snapshot).chain(evaluations());
    let names: IndexSet<_> = sources().flat_map(|source| source.metrics.keys()).collect();
    let head: Vec<_> = ["Metric", "Validation"]
        .into_iter()
        .chain(evaluations().map(|evaluation| evaluation.node.as_str()))
        .collect();
    let rows = names.into_iter().map(|name| {
        let values = sources().map(|source| source.metrics.get(name).map(|value| general(*value, 4)));

        std::iter::once(name.clone())
            .chain(values.map(Option::unwrap_or_default))
            .collect()
    });

    table(&head, rows)
}

fn evaluated(report: &Value, add: &mut impl FnMut(&str, String)) {
    let metric = report["metric"].as_str().unwrap_or_default();
    let losses = each(&report["losses"])
        .take(10)
        .map(|loss| vec![shown(&loss["feature"]), shown(&loss["loss"])]);
    add(
        "What matters",
        table(&["Feature", &format!("{metric}, worse without it by")], losses),
    );

    for grouping in each(&report["groups"]) {
        let column = shown(&grouping["column"]);
        add(&format!("By {column}"), grouped(&column, metric, &grouping["groups"]));
    }

    for compared in each(&report["fairness"]) {
        let title = format!(
            "Fairness by {}, for the outcome {}",
            shown(&compared["column"]),
            shown(&compared["outcome"])
        );
        let measures = compared["measures"].as_object().into_iter().flatten();
        let rows = measures.map(|(name, value)| vec![fairness(name).to_owned(), shown(value)]);
        add(
            &title,
            table(&["The group with the lowest rate, against the highest", "Ratio"], rows),
        );
    }

    add(
        "Warnings of the evaluation",
        list(each(&report["warnings"]).map(|warning| shown(&warning["message"]))),
    );
}

/// The four metrics of each group that people read first.
fn grouped(column: &str, metric: &str, groups: &Value) -> String {
    let first: IndexMap<String, f64> = serde_json::from_value(groups[0]["metrics"].clone()).unwrap_or_default();
    let names: Vec<_> = metrics::sorted(&first, metric).into_keys().take(4).collect();
    let head: Vec<_> = [column, "Rows"]
        .into_iter()
        .chain(names.iter().map(String::as_str))
        .collect();
    let rows = each(groups).map(|group| {
        let values = names
            .iter()
            .map(|name| group["metrics"].get(name).map(shown).unwrap_or_default());

        [shown(&group["value"]), shown(&group["rows"])]
            .into_iter()
            .chain(values)
            .collect()
    });

    table(&head, rows)
}

fn fairness(measure: &str) -> &str {
    match measure {
        "demographic_parity" => "Gets the outcome as often",
        "equal_opportunity" => "Gets the outcome as often when it should",
        "equalized_odds" => "Is right and wrong as often",
        "predictive_parity" => "Is right as often when it says so",
        other => other,
    }
}

fn each(list: &Value) -> impl Iterator<Item = &Value> {
    list.as_array().into_iter().flatten()
}

fn shown(value: &Value) -> String {
    match value.as_f64().filter(|_| value.is_f64()) {
        Some(number) => general(number, 4),
        None => spelled(value),
    }
}

fn list(items: impl Iterator<Item = String>) -> String {
    items.map(|item| format!("- {item}")).collect::<Vec<_>>().join("\n")
}

/// Nothing without rows.
fn table(head: &[&str], rows: impl IntoIterator<Item = Vec<String>>) -> String {
    let line = |cells: &[String]| {
        // A value must not break the table.
        let cells = cells.iter().map(|cell| cell.replace('|', r"\|").replace('\n', " "));

        format!("| {} |", cells.collect::<Vec<_>>().join(" | "))
    };
    let rows: Vec<_> = rows.into_iter().map(|row| line(&row)).collect();

    if rows.is_empty() {
        return String::new();
    }

    let head: Vec<_> = head.iter().map(|name| (*name).to_owned()).collect();

    [line(&head), line(&vec!["---".to_owned(); head.len()])]
        .into_iter()
        .chain(rows)
        .collect::<Vec<_>>()
        .join("\n")
}
