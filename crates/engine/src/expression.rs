//! Variables, typed literals and the purity rule. Expressions are Polars SQL.

use std::sync::LazyLock;

use indexmap::IndexMap;
use regex::{Captures, Regex};
use serde::{Deserialize, Serialize};
use serde_json::Value;

use crate::Refusal;

static VARIABLE: LazyLock<Regex> = LazyLock::new(|| pattern(r"\$\{\s*([a-z]+)\.([a-z][a-z0-9_]*)\s*\}"));
static TEXT: LazyLock<Regex> = LazyLock::new(|| pattern(r"'(?:[^']|'')*'"));
static IMPURE: LazyLock<Regex> =
    LazyLock::new(|| pattern(r"(?i)\b(NOW|RANDOM|CURRENT_DATE|CURRENT_TIMESTAMP|CURRENT_TIME|LOCALTIMESTAMP)\b"));

fn pattern(text: &str) -> Regex {
    Regex::new(text).expect("the pattern is written in this file")
}

/// The value of a parameter. Dates are apart from texts, because SQL writes them differently.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
#[serde(untagged)]
pub enum Scalar {
    Bool(bool),
    Integer(i64),
    Float(f64),
    Date(Moment),
    Text(String),
}

/// A day such as `2026-01-31`, or a moment such as `2026-01-31T08:00:00`.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(tag = "moment", content = "at", rename_all = "snake_case")]
pub enum Moment {
    Day(String),
    Time(String),
}

/// What a definition may refer to while it is compiled.
#[derive(Clone, Debug, Default)]
pub struct Context {
    /// The logical date of a build, as `2026-01-31`.
    pub run_date: String,
    pub environment: String,
    pub params: IndexMap<String, Scalar>,
}

impl Context {
    /// An expression with its variables as typed literals, so that a value can never bring code of its own.
    pub fn render(&self, expression: &str) -> Result<String, Refusal> {
        if expression.trim().is_empty() {
            return Err(Refusal::new("The expression is empty"));
        }

        if let Some(found) = IMPURE.captures(&TEXT.replace_all(expression, "''")) {
            return Err(Refusal::new(format!(
                "{} is not allowed, because a build must give the same result each time. Use ${{run.date}}",
                found[1].to_uppercase()
            )));
        }

        self.replaced(expression, Scalar::literal)
    }

    /// A path or a file name with its variables as text.
    pub fn text(&self, template: &str) -> Result<String, Refusal> {
        self.replaced(template, Scalar::plain)
    }

    /// The settings of a step. A value that is nothing but one variable keeps the type of the variable.
    pub fn resolve(&self, value: &Value) -> Result<Value, Refusal> {
        Ok(match value {
            Value::String(text) => match VARIABLE.captures(text) {
                Some(found) if found[0] == **text => self.variable(&found[1], &found[2])?.json(),
                _ => Value::String(self.text(text)?),
            },
            Value::Array(items) => items.iter().map(|item| self.resolve(item)).collect::<Result<_, _>>()?,
            Value::Object(entries) => Value::Object(
                entries
                    .iter()
                    .map(|(key, item)| Ok((key.clone(), self.resolve(item)?)))
                    .collect::<Result<_, Refusal>>()?,
            ),
            other => other.clone(),
        })
    }

    pub fn variable(&self, space: &str, name: &str) -> Result<Scalar, Refusal> {
        match (space, name) {
            ("run", "date") => Ok(Scalar::Date(Moment::Day(self.run_date.clone()))),
            ("params", name) => self.params.get(name).cloned().ok_or_else(|| {
                let known = self.params.keys().map(String::as_str).collect::<Vec<_>>().join(", ");
                let known = if known.is_empty() { "none" } else { &known };

                Refusal::new(format!("Unknown parameter {name}. The manifest defines: {known}"))
            }),
            _ => Err(Refusal::new(format!(
                "Unknown variable ${{{space}.{name}}}. Use ${{params.name}} or ${{run.date}}"
            ))),
        }
    }

    fn replaced(&self, text: &str, write: fn(&Scalar) -> String) -> Result<String, Refusal> {
        let mut refused = None;
        let found = VARIABLE.replace_all(text, |found: &Captures<'_>| {
            self.variable(&found[1], &found[2])
                .map(|value| write(&value))
                .unwrap_or_else(|error| {
                    refused.get_or_insert(error);
                    String::new()
                })
        });

        match refused {
            Some(error) => Err(error),
            None => Ok(found.into_owned()),
        }
    }
}

impl Scalar {
    pub fn literal(&self) -> String {
        match self {
            Self::Bool(true) => "TRUE".into(),
            Self::Bool(false) => "FALSE".into(),
            Self::Integer(number) => number.to_string(),
            Self::Float(number) => format!("{number:?}"),
            Self::Date(Moment::Day(day)) => format!("DATE '{day}'"),
            Self::Date(Moment::Time(time)) => format!("TIMESTAMP '{}'", time.replacen('T', " ", 1)),
            Self::Text(text) => format!("'{}'", text.replace('\'', "''")),
        }
    }

    pub fn plain(&self) -> String {
        match self {
            Self::Bool(value) => value.to_string(),
            Self::Integer(number) => number.to_string(),
            Self::Float(number) => format!("{number:?}"),
            Self::Date(Moment::Day(text) | Moment::Time(text)) | Self::Text(text) => text.clone(),
        }
    }

    pub fn json(&self) -> Value {
        match self {
            Self::Bool(value) => (*value).into(),
            Self::Integer(number) => (*number).into(),
            Self::Float(number) => (*number).into(),
            Self::Date(Moment::Day(text) | Moment::Time(text)) | Self::Text(text) => text.clone().into(),
        }
    }
}

/// The name of a column as SQL.
pub fn quoted(name: &str) -> String {
    format!("\"{}\"", name.replace('"', "\"\""))
}

/// Every `namespace.name` that a definition mentions, in the order of the alphabet.
pub fn variables_in(definition: &Value) -> Vec<(String, String)> {
    let text = definition.to_string();
    let mut found: Vec<_> = VARIABLE
        .captures_iter(&text)
        .map(|found| (found[1].to_owned(), found[2].to_owned()))
        .collect();
    found.sort_unstable();
    found.dedup();
    found
}

#[cfg(test)]
mod tests {
    use serde_json::json;

    use super::*;

    fn context() -> Context {
        Context {
            run_date: "2026-01-31".into(),
            environment: "dev".into(),
            params: IndexMap::from([
                ("limit".to_owned(), Scalar::Integer(5)),
                ("rate".to_owned(), Scalar::Float(2.0)),
                ("name".to_owned(), Scalar::Text("O'Hara; DROP TABLE x".into())),
                (
                    "start".to_owned(),
                    Scalar::Date(Moment::Time("2026-01-01T08:00:00".into())),
                ),
            ]),
        }
    }

    #[test]
    fn a_variable_becomes_a_typed_literal() {
        let sql = "a > ${params.limit} AND b < ${ params.rate } AND c = ${params.name} AND d >= ${run.date}";

        assert_eq!(
            context().render(sql).unwrap(),
            "a > 5 AND b < 2.0 AND c = 'O''Hara; DROP TABLE x' AND d >= DATE '2026-01-31'"
        );
        assert_eq!(
            context().render("${params.start}").unwrap(),
            "TIMESTAMP '2026-01-01 08:00:00'"
        );
    }

    #[test]
    fn what_differs_from_build_to_build_is_refused() {
        assert!(
            context()
                .render("ts < now()")
                .unwrap_err()
                .message
                .starts_with("NOW is not allowed")
        );
        assert!(context().render("note = 'now or never'").is_ok());
        assert!(context().render("  ").is_err());
    }

    #[test]
    fn an_unknown_variable_names_the_known_ones() {
        let error = context().render("${params.limt}").unwrap_err();

        assert_eq!(
            error.message,
            "Unknown parameter limt. The manifest defines: limit, rate, name, start"
        );
        assert!(context().render("${env.home}").is_err());
    }

    #[test]
    fn a_setting_that_is_one_variable_keeps_its_type() {
        let settings = json!({ "rows": "${params.limit}", "file": "out/${params.limit}.csv", "deep": ["${run.date}"] });

        assert_eq!(
            context().resolve(&settings).unwrap(),
            json!({ "rows": 5, "file": "out/5.csv", "deep": ["2026-01-31"] })
        );
    }

    #[test]
    fn a_definition_lists_its_variables_once() {
        let definition = json!({ "a": "${params.x} ${run.date}", "b": ["${params.x}"] });

        assert_eq!(
            variables_in(&definition),
            [("params".into(), "x".into()), ("run".into(), "date".into())]
        );
    }
}
