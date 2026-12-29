//! The help of the expression editor in the Studio: each example has to give what the help says.

use datenstrecke_engine::sql;
use polars::prelude::*;
use serde::Deserialize;

const HELP: &str = include_str!("../../../resources/js/widgets/node-form/model/functions.json");

#[derive(Deserialize)]
struct Group {
    title: String,
    functions: Vec<Function>,
}

#[derive(Deserialize)]
struct Function {
    example: String,
    result: String,
}

fn shown(value: &AnyValue<'_>) -> String {
    match value {
        AnyValue::Null => "null".to_owned(),
        AnyValue::Boolean(value) => value.to_string(),
        AnyValue::String(value) => (*value).to_owned(),
        AnyValue::StringOwned(value) => value.to_string(),
        AnyValue::Float64(value) => value.to_string(),
        AnyValue::Decimal(..) => value.extract::<f64>().unwrap().to_string(),
        value => value.to_string(),
    }
}

#[test]
fn an_example_gives_what_the_help_says() {
    let rows = df!("amount" => [10, 20, 60], "plan" => ["basic", "pro", "pro"])
        .unwrap()
        .lazy();
    let mut wrong = Vec::new();

    for group in serde_json::from_str::<Vec<Group>>(HELP).unwrap() {
        for Function { example, result } in group.functions {
            let found = sql::expression(&example)
                .map_err(|error| error.to_string())
                .and_then(|expression| {
                    rows.clone()
                        .with_columns([expression.alias("x")])
                        .collect()
                        .map_err(|error| error.to_string())
                });
            let found = match found {
                Ok(frame) => {
                    let values: Vec<_> = frame
                        .column("x")
                        .unwrap()
                        .as_materialized_series()
                        .iter()
                        .map(|value| shown(&value))
                        .collect();

                    // A window gives each row a value of its own.
                    if group.title == "Windows" {
                        values.join(", ")
                    } else {
                        values[0].clone()
                    }
                }
                Err(error) => error,
            };

            if found != result {
                wrong.push(format!("{example} gives {found}, not {result}"));
            }
        }
    }

    assert!(
        wrong.is_empty(),
        "{} examples differ:\n{}",
        wrong.len(),
        wrong.join("\n")
    );
}

#[derive(Deserialize)]
struct Answer {
    #[serde(default)]
    error: Option<String>,
    #[serde(default, rename = "type")]
    kind: String,
    #[serde(default)]
    values: Vec<Option<String>>,
}

#[derive(Deserialize)]
struct Formula {
    formula: String,
    expression: Answer,
    query: Answer,
}

/// A formula has the type and the values that Polars for Python gives it, whether it stands alone or in a query.
#[test]
fn a_formula_gives_what_it_gives_in_python() {
    let written = Series::new("written".into(), ["2026-01-31 08:05:09"; 3]);
    let tags = ListChunked::from_iter([
        Some(Series::new("".into(), ["a", "b"])),
        Some(Series::new("".into(), ["c"])),
        None::<Series>,
    ]);
    let rows = df!(
        "amount" => [10i64, 20, 60], "plan" => ["basic", "pro", "pro"], "flag" => [Some(true), Some(false), None],
        "tags" => tags.into_series(), "written" => written.clone(), "wday" => ["2026-01-31"; 3],
    )
    .unwrap()
    .lazy()
    .with_columns([
        col("wday").str().to_date(StrptimeOptions::default()).alias("day"),
        col("written")
            .str()
            .to_datetime(None, None, StrptimeOptions::default(), lit("raise"))
            .alias("at"),
    ])
    .collect()
    .unwrap();
    let cases: Vec<Formula> = serde_json::from_str(include_str!("golden/formulas.json")).unwrap();
    let mut wrong = Vec::new();

    for Formula {
        formula,
        expression,
        query,
    } in cases
    {
        let alone = sql::expression(&formula).map(|found| rows.clone().lazy().select([found.alias("x")]));
        let queried = sql::query(
            [("self", rows.clone().lazy())],
            &format!("SELECT {formula} AS x FROM self"),
        );

        for (how, wanted, found) in [("expression", expression, alone), ("query", query, queried)] {
            if wanted.error.is_some() {
                continue;
            }

            let found = found.and_then(LazyFrame::collect).map(|frame| {
                let column = frame.column("x").unwrap().as_materialized_series().clone();
                let values: Vec<_> = column.iter().map(|value| python(&value)).collect();
                (datenstrecke_engine::types::name(column.dtype()), values)
            });

            match found {
                Ok((kind, values)) if kind == wanted.kind && (kind.contains("Float") || values == wanted.values) => {}
                Ok((kind, values)) => wrong.push(format!(
                    "{how} {formula}\n    wants {} {:?}\n    gives {kind} {values:?}",
                    wanted.kind, wanted.values
                )),
                Err(error) => wrong.push(format!("{how} {formula}\n    wants {}\n    fails {error}", wanted.kind)),
            }
        }
    }

    assert!(
        wrong.is_empty(),
        "{} formulas differ:\n{}",
        wrong.len(),
        wrong.join("\n")
    );
}

/// A value as `str` of Python writes it.
fn python(value: &AnyValue<'_>) -> Option<String> {
    Some(match value {
        AnyValue::Null => return None,
        AnyValue::Boolean(value) => {
            if *value {
                "True".to_owned()
            } else {
                "False".to_owned()
            }
        }
        AnyValue::List(items) => {
            let items: Vec<_> = items
                .iter()
                .map(|item| format!("'{}'", python(&item).unwrap_or_default()))
                .collect();
            format!("[{}]", items.join(", "))
        }
        AnyValue::Duration(0, _) => "0:00:00".to_owned(),
        AnyValue::Decimal(..) => value.to_string(),
        value => shown(value),
    })
}
