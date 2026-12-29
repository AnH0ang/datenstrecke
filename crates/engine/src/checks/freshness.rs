use jiff::{Timestamp, civil, tz::TimeZone};
use polars::prelude::*;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use super::{Found, Rule, Subject, Verdict};
use crate::Refusal;
use crate::expression::Context;
use crate::flow::Duration;
use crate::ops::fields::ColumnName;

/// The newest value of a time column is recent enough.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct Freshness {
    #[schemars(with = "ColumnName")]
    column: String,
    /// Such as `2d`, counted back from the end of the run date.
    max_age: Duration,
}

const DAY: f64 = 86_400.0;

impl Rule for Freshness {
    fn salt(&self, context: &Context) -> Option<String> {
        Some(context.run_date.clone())
    }

    fn aggregate(&self, _: &str) -> Vec<(String, Expr)> {
        let time = col(self.column.as_str()).cast(DataType::Datetime(TimeUnit::Microseconds, None));

        vec![("newest".to_owned(), time.max().cast(DataType::Int64))]
    }

    fn verdict(&self, found: &Found, subject: &Subject<'_>) -> Result<Verdict, Refusal> {
        let Some(newest) = found.get("newest").and_then(AnyValue::extract::<i64>) else {
            return Ok(Verdict::failed(format!("{} has no value", self.column)));
        };
        let wrong = |error: jiff::Error| Refusal::new(error.to_string());
        let day: civil::Date = subject.context.run_date.parse().map_err(wrong)?;
        let newest = Timestamp::from_microsecond(newest)
            .map_err(wrong)?
            .to_zoned_datetime(TimeZone::UTC)
            .datetime();
        let age = day
            .tomorrow()
            .map_err(wrong)?
            .at(0, 0, 0, 0)
            .duration_since(newest)
            .as_secs_f64()
            .max(0.0);
        #[expect(
            clippy::cast_precision_loss,
            reason = "no such time is longer than what a float holds"
        )]
        let passed = age <= self.max_age.seconds() as f64 + DAY;

        Ok(Verdict::of(passed, format!("newest value is {}", newest.strftime("%Y-%m-%d %H:%M"))).with(age / DAY))
    }
}
