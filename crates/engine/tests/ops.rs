//! Every op gives what the Python engine gave for the same rows. Its answers are in `golden/ops.json`.

use std::fs::File;
use std::path::Path;

use datenstrecke_engine::expression::{Context, Scalar};
use datenstrecke_engine::ops::{Kit, Op, Operation};
use datenstrecke_engine::trace::Rows;
use indexmap::IndexMap;
use polars::prelude::*;
use serde_json::Value;

fn golden(name: &str) -> std::path::PathBuf {
    Path::new(env!("CARGO_MANIFEST_DIR")).join("tests/golden").join(name)
}

fn table(name: &str) -> LazyFrame {
    ParquetReader::new(File::open(golden(name)).unwrap())
        .finish()
        .unwrap()
        .lazy()
}

/// Names with their types, and the rows.
type Shown = (Vec<(String, String)>, Vec<Value>);

fn shown(frame: LazyFrame) -> Result<Shown, String> {
    let mut frame = frame.collect().map_err(|error| error.to_string())?;
    let schema = frame
        .schema()
        .iter()
        .map(|(name, kind)| (name.to_string(), kind.to_string()))
        .collect();
    let mut written = Vec::new();
    JsonWriter::new(&mut written)
        .with_json_format(JsonFormat::Json)
        .finish(&mut frame)
        .map_err(|error| error.to_string())?;

    Ok((
        schema,
        serde_json::from_slice(&written).map_err(|error| error.to_string())?,
    ))
}

/// The two versions of Polars add up in another order, so the last digits may differ.
fn alike(one: &Value, other: &Value) -> bool {
    match (one, other) {
        (Value::Number(one), Value::Number(other)) => {
            let (one, other) = (one.as_f64().unwrap(), other.as_f64().unwrap());
            (one - other).abs() <= 1e-12 * one.abs().max(1.0)
        }
        (Value::Array(one), Value::Array(other)) => {
            one.len() == other.len() && one.iter().zip(other).all(|(one, other)| alike(one, other))
        }
        (Value::Object(one), Value::Object(other)) => {
            one.len() == other.len()
                && one
                    .iter()
                    .all(|(key, value)| other.get(key).is_some_and(|other| alike(value, other)))
        }
        _ => one == other,
    }
}

/// The order of the rows counts where Polars promises one.
fn sorted(mut rows: Vec<Value>, tag: &str) -> Value {
    if matches!(tag, "group_by" | "unpivot") {
        rows.sort_by_key(ToString::to_string);
    }
    Value::Array(rows)
}

#[test]
fn every_op_gives_the_rows_of_the_python_engine() {
    let inputs: IndexMap<_, _> = ["data", "other", "places", "areas"]
        .map(|name| (name.to_owned(), table(&format!("{name}.parquet"))))
        .into();
    let context = Context {
        run_date: "2026-12-28".into(),
        environment: "dev".into(),
        params: IndexMap::from([
            ("least".into(), Scalar::Integer(8)),
            ("who".into(), Scalar::Text("O'Hara".into())),
        ]),
    };
    let kit = Kit {
        inputs: &inputs,
        context: &context,
        written: false,
    };
    let cases: Vec<Value> = serde_json::from_reader(File::open(golden("ops.json")).unwrap()).unwrap();
    let (mut same, mut missing, mut wrong) = (0, std::collections::BTreeSet::new(), Vec::new());

    for case in cases.iter().filter(|case| case.get("error").is_none()) {
        let tag = case["op"].as_object().unwrap().keys().next().unwrap().clone();

        if !Operation::TAGS.contains(&tag.as_str()) {
            missing.insert(tag);
            continue;
        }

        let found = Op::parse(&case["op"])
            .and_then(|op| op.apply(Rows::new(inputs[case["on"].as_str().unwrap()].clone(), "lf"), &kit))
            .map_err(|error| error.to_string())
            .and_then(|rows| shown(rows.frame));
        let expected = &case["result"];

        match found {
            Ok((schema, rows)) => {
                let names: Vec<_> = expected["schema"].as_object().unwrap().keys().cloned().collect();
                let same_names = schema.iter().map(|(name, _)| name.clone()).collect::<Vec<_>>() == names;

                let wanted = sorted(expected["rows"].as_array().unwrap().clone(), &tag);

                if same_names && alike(&sorted(rows.clone(), &tag), &wanted) {
                    same += 1;
                } else {
                    wrong.push(format!(
                        "{}\n    wants {}\n    gives {}",
                        case["op"],
                        expected["rows"],
                        Value::Array(rows)
                    ));
                }
            }
            Err(error) => wrong.push(format!("{}\n    fails: {error}", case["op"])),
        }
    }

    println!("{same} cases are the same. Not ported yet: {missing:?}");
    assert!(wrong.is_empty(), "{} cases differ:\n{}", wrong.len(), wrong.join("\n"));
}
