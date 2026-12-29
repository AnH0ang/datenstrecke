use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use super::Step;
use super::fields::{Expression, NewColumn};
use super::kit::{Kit, computed};
use crate::Refusal;
use crate::trace::Rows;

/// Counts the days, or other units, from one time to another.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct DateDiff {
    /// The start: a column, or an expression.
    #[schemars(with = "Expression")]
    from: String,
    /// The end, such as another column or `${run.date}`.
    #[schemars(with = "Expression")]
    to: String,
    #[serde(default)]
    unit: Unit,
    /// The column that gets the number.
    #[schemars(with = "NewColumn")]
    into: String,
}

#[derive(Clone, Copy, Debug, Default, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "snake_case")]
enum Unit {
    Second,
    Minute,
    Hour,
    #[default]
    Day,
    Week,
    Month,
    Quarter,
    Year,
}

impl Unit {
    const fn name(self) -> &'static str {
        match self {
            Self::Second => "second",
            Self::Minute => "minute",
            Self::Hour => "hour",
            Self::Day => "day",
            Self::Week => "week",
            Self::Month => "month",
            Self::Quarter => "quarter",
            Self::Year => "year",
        }
    }
}

impl Step for DateDiff {
    fn build(&self, rows: Rows, kit: &Kit<'_>) -> Result<Rows, Refusal> {
        let (from, to) = (kit.context.render(&self.from)?, kit.context.render(&self.to)?);
        let sql = format!("DATEDIFF('{}', {from}, {to})", self.unit.name());

        computed(rows, &[(self.into.clone(), sql)], kit)
    }

    fn expressions(&self) -> Vec<(String, String)> {
        vec![
            ("from".to_owned(), self.from.clone()),
            ("to".to_owned(), self.to.clone()),
        ]
    }
}
