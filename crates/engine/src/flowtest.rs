//! Flow tests: a transform on a few rows of fixture data, compared with the rows it should give.

use std::path::Path;

use indexmap::IndexMap;
use polars::prelude::*;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};
use serde_json::{Map, Value, json};

use crate::document::Document;
use crate::learning::features::is_number;
use crate::names::listed;
use crate::storage::Storage;
use crate::transforms::{Frames, Reads};
use crate::workspace::Workspace;
use crate::{Refusal, connections, shape};

/// One entry of `tests/*.yaml`. Fixture paths are relative to `tests/`.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
struct Case {
    transform: String,
    /// Input port to the file with its rows.
    inputs: IndexMap<String, String>,
    /// Output port to the file with the rows it should give.
    #[schemars(extend("minProperties" = 1))]
    expect: IndexMap<String, String>,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct TestResult {
    pub file: String,
    pub name: String,
    pub transform: String,
    pub passed: bool,
    pub message: String,
}

/// Runs every test of a project, whose files are in the folder `root`.
pub fn run(workspace: &Workspace, root: &Path) -> Vec<TestResult> {
    let is_test =
        |path: &str| path.starts_with("tests/") && Path::new(path).extension().is_some_and(|kind| kind == "yaml");
    let files = &workspace.project.files;
    let mut results = Vec::new();

    for (file, text) in files.iter().filter(|(path, _)| is_test(path)) {
        let mut push = |name: &str, transform: &str, message: String| {
            results.push(TestResult {
                file: file.clone(),
                name: name.to_owned(),
                transform: transform.to_owned(),
                passed: message.is_empty(),
                message,
            });
        };
        let entries = match Document::parse(text) {
            Ok(document) => document.value(),
            Err(error) => {
                push("", "", error.message);
                continue;
            }
        };

        for (name, value) in entries.as_object().into_iter().flatten() {
            let found = shape::read::<Case>(value)
                .map_err(|errors| {
                    errors
                        .into_iter()
                        .next()
                        .unwrap_or_else(|| Refusal::new("The test is not valid"))
                })
                .and_then(|case| compare(workspace, root, &case));
            push(
                name,
                value["transform"].as_str().unwrap_or_default(),
                found.err().map(|error| error.message).unwrap_or_default(),
            );
        }
    }

    results
}

fn fixture(root: &Path, path: &str) -> Result<LazyFrame, Refusal> {
    let is_csv = Path::new(path).extension().is_some_and(|extension| extension == "csv");
    let options = if is_csv {
        Map::from_iter([("try_parse_dates".to_owned(), json!(true))])
    } else {
        Map::new()
    };

    connections::read_file(&Storage::disk(root.join("tests")), path, &options)
}

fn compare(workspace: &Workspace, root: &Path, case: &Case) -> Result<(), Refusal> {
    let transform = workspace
        .project
        .transforms()
        .get(&case.transform)
        .filter(|transform| transform.is_plan());
    let transform = transform.ok_or_else(|| {
        Refusal::new(format!(
            "{} is not a transform that works on rows alone",
            case.transform
        ))
    })?;

    if let Some(port) = transform.inputs().keys().find(|port| !case.inputs.contains_key(*port)) {
        return Err(Refusal::new(format!("The test gives no rows for the input {port}")));
    }

    let frames = case
        .inputs
        .iter()
        .map(|(port, path)| Ok((port.clone(), fixture(root, path)?)));
    let frames: Frames = frames.collect::<Result<_, Refusal>>()?;
    let found = transform.compile(&Reads {
        context: &workspace.context,
        frames,
        models: IndexMap::new(),
        python: &*workspace.python,
        tags: IndexMap::new(),
    })?;

    for (port, path) in &case.expect {
        let rows = found.get(port).cloned().ok_or_else(|| {
            let known: Vec<_> = found.keys().collect();
            Refusal::new(format!(
                "{} has no output {port}. It gives: {}",
                case.transform,
                listed(&known)
            ))
        })?;
        same(rows.collect()?, fixture(root, path)?.collect()?)?;
    }

    Ok(())
}

/// Says what is different between the rows of a transform and the expected ones, in whatever order they are.
fn same(rows: DataFrame, expected: DataFrame) -> Result<(), Refusal> {
    let names = |frame: &DataFrame| {
        frame
            .get_column_names()
            .into_iter()
            .map(ToString::to_string)
            .collect::<Vec<_>>()
    };
    let (found, wanted) = (names(&rows), names(&expected));

    if found != wanted {
        return Err(Refusal::new(format!(
            "The columns are {}, and should be {}",
            listed(&found),
            listed(&wanted)
        )));
    }

    if rows.height() != expected.height() {
        return Err(Refusal::new(format!(
            "There are {} rows, and should be {}",
            rows.height(),
            expected.height()
        )));
    }

    // A file knows fewer types than a transform, so the types of the transform count.
    let casts: Vec<_> = rows
        .schema()
        .iter()
        .map(|(name, kind)| cast(name, kind, expected.schema()))
        .collect();
    let expected = expected.lazy().with_columns(casts).collect()?;
    let (rows, expected) = (sorted(rows)?, sorted(expected)?);

    for name in &found {
        let (one, other) = (rows.column(name)?, expected.column(name)?);
        let wrong = (0..one.len()).find(|row| match (one.get(*row), other.get(*row)) {
            (Ok(one), Ok(other)) => !alike(&one, &other),
            _ => true,
        });

        if let Some(row) = wrong {
            let row = |frame: &DataFrame| frame.slice((row, 1usize)).to_string();

            return Err(Refusal::new(format!(
                "{name} differs.\nIt is\n{}\nand should be\n{}",
                row(&rows),
                row(&expected)
            )));
        }
    }

    Ok(())
}

fn cast(name: &PlSmallStr, kind: &DataType, given: &Schema) -> Expr {
    let column = col(name.clone());

    match (given.get(name), kind) {
        (Some(DataType::String), DataType::Datetime(..) | DataType::Date | DataType::Time) => {
            column
                .str()
                .strptime(kind.clone(), StrptimeOptions::default(), lit("raise"))
        }
        _ => column.cast(kind.clone()),
    }
}

/// By all columns that can be sorted.
fn sorted(frame: DataFrame) -> PolarsResult<DataFrame> {
    let columns: Vec<_> = frame
        .schema()
        .iter()
        .filter(|(_, kind)| !kind.is_nested())
        .map(|(name, _)| name.clone())
        .collect();

    if columns.is_empty() {
        Ok(frame)
    } else {
        frame.sort(columns, SortMultipleOptions::default().with_maintain_order(true))
    }
}

/// Numbers with a point are the same when they differ only by rounding.
fn alike(one: &AnyValue<'_>, other: &AnyValue<'_>) -> bool {
    if one.is_float() && is_number(&other.dtype()) {
        let (one, other) = (one.extract::<f64>(), other.extract::<f64>());

        return one.zip(other).is_some_and(|(one, other)| {
            one == other || (one.is_nan() && other.is_nan()) || (one - other).abs() <= 1e-5 * other.abs() + 1e-8
        });
    }

    one == other
}

/// The JSON Schema of a file with flow tests.
pub fn schema() -> Value {
    shape::schema_of::<IndexMap<String, Case>>("datenstrecke tests")
}
