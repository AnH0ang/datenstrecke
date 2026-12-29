use polars::prelude::*;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use super::fields::NewColumn;
use super::pick::named;
use super::{Kit, Step};
use crate::Refusal;
use crate::trace::{Rows, Term, texts};

/// Keeps one row per key.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct Unique {
    /// Key columns. Empty means all columns.
    #[serde(default)]
    by: Vec<String>,
    #[serde(default)]
    keep: Keep,
    /// A new column with the number of rows that had the key.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    #[schemars(with = "Option<NewColumn>")]
    count: Option<String>,
}

#[derive(Clone, Copy, Debug, Default, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "snake_case")]
enum Keep {
    #[default]
    First,
    Last,
    Any,
    None,
}

impl Step for Unique {
    fn build(&self, mut rows: Rows, _: &Kit<'_>) -> Result<Rows, Refusal> {
        if let Some(name) = &self.count {
            let (keys, code) = if self.by.is_empty() {
                (vec![as_struct(vec![all().as_expr()])], "pl.struct(pl.all())".to_owned())
            } else {
                (self.by.iter().map(|name| col(name.as_str())).collect(), texts(&self.by))
            };
            let counted = Term::new(len().over(keys)?, format!("pl.len().over({code})"));

            rows = rows.with_columns(&[counted.alias(name)]);
        }

        let (keep, word) = match self.keep {
            Keep::First => (UniqueKeepStrategy::First, "first"),
            Keep::Last => (UniqueKeepStrategy::Last, "last"),
            Keep::Any => (UniqueKeepStrategy::Any, "any"),
            Keep::None => (UniqueKeepStrategy::None, "none"),
        };
        let subset = (!self.by.is_empty()).then(|| named(&self.by, true));
        let shown = if self.by.is_empty() {
            "None".to_owned()
        } else {
            texts(&self.by)
        };

        Ok(rows.call(
            "unique",
            &format!("{shown}, keep='{word}', maintain_order=True"),
            |frame| frame.unique_stable(subset, keep),
        ))
    }
}
