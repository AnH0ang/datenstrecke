use polars::prelude::*;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use super::fields::ColumnName;
use super::{Kit, Step};
use crate::Refusal;
use crate::trace::{Rows, Term};

/// Takes the year, the weekday and other parts of a date.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct DateParts {
    #[schemars(with = "ColumnName")]
    column: String,
    /// A new column for each. Weekdays count from Monday, 1.
    #[schemars(length(min = 1))]
    parts: Vec<Part>,
    /// How the new names start. Without it, with the old name and `_`.
    prefix: Option<String>,
}

#[derive(Clone, Copy, Debug, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "snake_case")]
enum Part {
    Date,
    Year,
    Quarter,
    Month,
    Week,
    Day,
    Weekday,
    Weekend,
    DayOfYear,
    Hour,
    Minute,
    Second,
}

impl Step for DateParts {
    fn build(&self, rows: Rows, _: &Kit<'_>) -> Result<Rows, Refusal> {
        let prefix = self.prefix.clone().unwrap_or_else(|| format!("{}_", self.column));
        let terms: Vec<_> = self
            .parts
            .iter()
            .map(|part| {
                let (name, method, take) = part.taken();
                let mut term = Term::column(&self.column).call(&format!("dt.{method}"), "", take);

                if matches!(part, Part::Weekend) {
                    term = Term::new(term.expr.gt_eq(lit(6)), format!("({} >= 6)", term.code));
                }

                term.alias(&format!("{prefix}{name}"))
            })
            .collect();

        Ok(rows.with_columns(&terms))
    }
}

impl Part {
    /// The name in YAML, the method of Polars, and what it does.
    fn taken(self) -> (&'static str, &'static str, fn(Expr) -> Expr) {
        match self {
            Self::Date => ("date", "date", |time| time.dt().date()),
            Self::Year => ("year", "year", |time| time.dt().year()),
            Self::Quarter => ("quarter", "quarter", |time| time.dt().quarter()),
            Self::Month => ("month", "month", |time| time.dt().month()),
            Self::Week => ("week", "week", |time| time.dt().week()),
            Self::Day => ("day", "day", |time| time.dt().day()),
            Self::Weekday => ("weekday", "weekday", |time| time.dt().weekday()),
            Self::Weekend => ("weekend", "weekday", |time| time.dt().weekday()),
            Self::DayOfYear => ("day_of_year", "ordinal_day", |time| time.dt().ordinal_day()),
            Self::Hour => ("hour", "hour", |time| time.dt().hour()),
            Self::Minute => ("minute", "minute", |time| time.dt().minute()),
            Self::Second => ("second", "second", |time| time.dt().second()),
        }
    }
}
