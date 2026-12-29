use polars::prelude::*;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use super::fields::Pattern;
use super::pick::Chosen;
use super::round::changed;
use super::{Kit, Step};
use crate::Refusal;
use crate::trace::{Rows, text};

/// Finds a text and puts another one in its place.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct Replace {
    columns: Chosen,
    #[serde(default, skip_serializing_if = "String::is_empty")]
    suffix: String,
    /// The text to find.
    #[schemars(with = "Pattern")]
    find: String,
    /// What comes in its place. Empty removes it.
    #[serde(default)]
    to: String,
    /// Find it anywhere in a value, only as a whole value, or as a regular expression.
    #[serde(default, rename = "match")]
    scope: Match,
    /// Capital and small letters are the same.
    #[serde(default)]
    ignore_case: bool,
}

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "snake_case")]
enum Match {
    #[default]
    Part,
    Whole,
    Pattern,
}

impl Step for Replace {
    fn build(&self, rows: Rows, _: &Kit<'_>) -> Result<Rows, Refusal> {
        let literal = self.scope == Match::Part && !self.ignore_case;
        let (find, to) = if literal {
            (self.find.clone(), self.to.clone())
        } else {
            (self.pattern(), self.replacement())
        };
        let arguments = format!(
            "{}, {}{}",
            text(&find),
            text(&to),
            if literal { ", literal=True" } else { "" }
        );
        let replaced = self.columns.each().call("str.replace_all", &arguments, |column| {
            column.str().replace_all(lit(find), lit(to), literal)
        });

        Ok(changed(rows, replaced, &self.suffix))
    }
}

impl Replace {
    fn pattern(&self) -> String {
        let pattern = if self.scope == Match::Pattern {
            self.find.clone()
        } else {
            regex::escape(&self.find)
        };
        let pattern = if self.scope == Match::Whole {
            format!("^{pattern}$")
        } else {
            pattern
        };

        if self.ignore_case {
            format!("(?i){pattern}")
        } else {
            pattern
        }
    }

    /// In a pattern, `$1` stands for the first group. Anywhere else it is only a text.
    fn replacement(&self) -> String {
        if self.scope == Match::Pattern {
            self.to.clone()
        } else {
            self.to.replace('$', "$$")
        }
    }
}
