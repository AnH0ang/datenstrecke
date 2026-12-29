use polars::prelude::*;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};
use serde_json::Value;

use super::fields::Tolerance;
use super::{Kit, Step};
use crate::Refusal;
use crate::trace::{Rows, text, texts};

/// Joins the nearest earlier or later row.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct JoinAsof {
    /// The input to join, by its port.
    with: String,
    /// The time or number column to match on.
    on: String,
    #[serde(default)]
    by: Vec<String>,
    #[serde(default)]
    strategy: Strategy,
    #[schemars(with = "Option<Tolerance>")]
    tolerance: Option<Value>,
}

#[derive(Clone, Copy, Debug, Default, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "snake_case")]
enum Strategy {
    #[default]
    Backward,
    Forward,
    Nearest,
}

impl Step for JoinAsof {
    fn reads(&self) -> Vec<&str> {
        vec![&self.with]
    }

    fn build(&self, rows: Rows, kit: &Kit<'_>) -> Result<Rows, Refusal> {
        let (strategy, word) = match self.strategy {
            Strategy::Backward => (AsofStrategy::Backward, "backward"),
            Strategy::Forward => (AsofStrategy::Forward, "forward"),
            Strategy::Nearest => (AsofStrategy::Nearest, "nearest"),
        };
        let by = (!self.by.is_empty()).then(|| {
            self.by
                .iter()
                .map(|name| name.as_str().into())
                .collect::<Vec<PlSmallStr>>()
        });
        let (tolerance, tolerance_str, shown) = match &self.tolerance {
            None => (None, None, "None".to_owned()),
            Some(Value::String(span)) => (None, Some(span.as_str().into()), text(span)),
            Some(Value::Number(number)) => {
                let value = number
                    .as_i64()
                    .map_or_else(|| Scalar::from(number.as_f64().unwrap_or_default()), Scalar::from);
                (Some(value), None, number.to_string())
            }
            Some(_) => return Err(Refusal::new("Give a number, or a time such as 2h").at("tolerance")),
        };
        // Both sides are sorted here. Polars cannot see that within groups, and would warn on every build...
        let options = AsOfOptions {
            strategy,
            tolerance,
            tolerance_str,
            left_by: by.clone(),
            right_by: by,
            allow_eq: true,
            check_sortedness: false,
        };
        let sorted = |frame: LazyFrame| frame.sort([self.on.as_str()], SortMultipleOptions::default());
        let joined = sorted(rows.frame)
            .join_builder()
            .with(sorted(kit.input(&self.with)?))
            .left_on([col(self.on.as_str())])
            .right_on([col(self.on.as_str())])
            .how(JoinType::AsOf(Box::new(options)))
            .suffix("_right")
            .finish()?;
        let (on, by) = (
            text(&self.on),
            if self.by.is_empty() {
                "None".to_owned()
            } else {
                texts(&self.by)
            },
        );
        let code = format!(
            "{}.sort({on}).join_asof({}.sort({on}), on={on}, by={by}, strategy='{word}', tolerance={shown})",
            rows.code, self.with
        );

        Ok(Rows::new(joined, code))
    }
}
