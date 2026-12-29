use polars::prelude::*;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use super::fields::{ColumnName, NewColumn, Pattern};
use super::{Kit, Step};
use crate::Refusal;
use crate::trace::{Rows, Term, text};

/// Takes the part of a text that fits a pattern.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct Extract {
    #[schemars(with = "ColumnName")]
    column: String,
    /// A regular expression. What its brackets find goes into the new columns.
    #[schemars(with = "Pattern")]
    pattern: String,
    /// A new column for each pair of brackets.
    #[schemars(with = "Vec<NewColumn>", length(min = 1))]
    into: Vec<String>,
}

impl Step for Extract {
    fn build(&self, rows: Rows, _: &Kit<'_>) -> Result<Rows, Refusal> {
        let pattern = regex::Regex::new(&self.pattern).map_err(|error| {
            let reason = error.to_string();
            Refusal::new(format!(
                "The pattern is not a regular expression: {}",
                reason.lines().last().unwrap_or_default()
            ))
            .at("pattern")
        })?;
        let groups = pattern.captures_len() - 1;

        if groups != self.into.len() {
            let names = self.into.len();
            return Err(Refusal::new(format!(
                "The pattern has {groups} pairs of brackets, and there are {names} new columns"
            )));
        }

        let terms: Vec<_> = self
            .into
            .iter()
            .zip(1..)
            .map(|(name, group)| {
                Term::column(&self.column)
                    .call("str.extract", &format!("{}, {group}", text(&self.pattern)), |column| {
                        column.str().extract(lit(self.pattern.as_str()), group)
                    })
                    .alias(name)
            })
            .collect();

        Ok(rows.with_columns(&terms))
    }
}
