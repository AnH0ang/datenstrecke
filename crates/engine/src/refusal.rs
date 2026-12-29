use std::sync::LazyLock;

use polars::error::PolarsError;
use regex::Regex;

use crate::names::column_missing;

/// A definition is wrong. The message is written for the person who edits it.
#[derive(Clone, Debug, PartialEq, Eq, thiserror::Error)]
#[error("{message}")]
pub struct Refusal {
    pub message: String,
    /// The place in the definition, such as `ops.2.filter`.
    pub field: String,
    pub code: &'static str,
}

impl Refusal {
    pub fn new(message: impl Into<String>) -> Self {
        Self {
            message: message.into(),
            field: String::new(),
            code: "invalid",
        }
    }

    #[must_use]
    pub fn at(self, field: impl Into<String>) -> Self {
        Self {
            field: field.into(),
            ..self
        }
    }

    #[must_use]
    pub fn with_code(self, code: &'static str) -> Self {
        Self { code, ..self }
    }
}

impl From<PolarsError> for Refusal {
    /// The first line says what is wrong. The rest is the plan, which nobody asked for.
    fn from(error: PolarsError) -> Self {
        static MISSING: LazyLock<Regex> = LazyLock::new(|| {
            Regex::new(r#"unable to find column "([^"]+)"; valid columns: \[(.*?)\]"#).expect("the pattern is fixed")
        });

        let text = error.to_string();

        // Polars lists every column when one is missing. The closest one helps more.
        if text.contains("files is disabled in this SQLContext") {
            return Self::new("A query reads datasets by their names, and no files");
        }

        match MISSING.captures(&text) {
            Some(found) => {
                let known: Vec<_> = found[2].split(", ").map(|name| name.trim_matches('"')).collect();
                Self::new(column_missing(&found[1], &known))
            }
            None => Self::new(text.lines().next().unwrap_or_default()),
        }
    }
}
