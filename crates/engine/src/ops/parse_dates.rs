use polars::prelude::*;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use super::fields::DateFormat;
use super::pick::Chosen;
use super::round::changed;
use super::{Kit, Step};
use crate::Refusal;
use crate::trace::{Rows, Term, text};

/// Reads dates and times that are written as text.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct ParseDates {
    columns: Chosen,
    #[serde(default, skip_serializing_if = "String::is_empty")]
    suffix: String,
    /// Formats such as `%d.%m.%Y`, tried in order. What fits none becomes null.
    #[schemars(with = "Vec<DateFormat>", length(min = 1))]
    formats: Vec<String>,
    #[serde(default)]
    to: Target,
}

#[derive(Clone, Copy, Debug, Default, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "snake_case")]
enum Target {
    #[default]
    Date,
    Datetime,
    Time,
}

impl Target {
    const fn kind(self) -> (DataType, &'static str) {
        match self {
            Self::Date => (DataType::Date, "pl.Date"),
            Self::Datetime => (DataType::Datetime(TimeUnit::Microseconds, None), "pl.Datetime"),
            Self::Time => (DataType::Time, "pl.Time"),
        }
    }

    fn read(self, column: Term, format: &str) -> Term {
        let (kind, name) = self.kind();
        let options = StrptimeOptions {
            format: Some(format.into()),
            strict: false,
            ..Default::default()
        };

        column.call(
            "str.strptime",
            &format!("{name}, {}, strict=False", text(format)),
            |column| column.str().strptime(kind, options, lit("raise")),
        )
    }
}

impl Step for ParseDates {
    fn build(&self, rows: Rows, _: &Kit<'_>) -> Result<Rows, Refusal> {
        let read = self
            .formats
            .iter()
            .map(|format| self.to.read(self.columns.each(), format))
            .reduce(|first, next| {
                let code = next.code.clone();
                first.call("fill_null", &code, |first| first.fill_null(next.expr))
            })
            .ok_or_else(|| Refusal::new("formats is empty. Give at least one").at("formats"))?;

        Ok(changed(rows, read, &self.suffix))
    }
}
