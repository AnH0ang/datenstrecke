use schemars::JsonSchema;
use serde::{Deserialize, Serialize};
use serde_json::Value;

use super::Step;
use super::fields::{self, Condition, Expression, NewColumn};
use super::kit::{Kit, computed};
use crate::Refusal;
use crate::expression::{Context, Scalar};
use crate::trace::Rows;

/// Gives each row the value of the first condition that is true.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct Case {
    /// The column that gets the value.
    #[schemars(with = "NewColumn")]
    into: String,
    /// Conditions with their values, tried in order.
    #[schemars(length(min = 1))]
    when: Vec<Branch>,
    /// The value of all other rows.
    #[serde(default)]
    otherwise: Given,
}

#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
struct Branch {
    /// A condition for one row.
    #[serde(rename = "if")]
    #[schemars(with = "Condition")]
    condition: String,
    /// The value of the rows for which it is the first true one.
    then: Given,
}

/// A fixed value, or one that an expression gives for each row.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
#[serde(untagged)]
pub enum Given {
    Computed(Computed),
    Fixed(#[schemars(with = "fields::Fixed")] Value),
}

#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct Computed {
    /// A Polars SQL expression, such as the name of a column.
    #[schemars(with = "Expression")]
    expr: String,
}

impl Default for Given {
    fn default() -> Self {
        Self::Fixed(Value::Null)
    }
}

impl Given {
    pub fn is_nothing(&self) -> bool {
        matches!(self, Self::Fixed(Value::Null))
    }

    pub fn sql(&self, context: &Context) -> Result<String, Refusal> {
        match self {
            Self::Computed(computed) => context.render(&computed.expr),
            Self::Fixed(Value::Null) => Ok("NULL".to_owned()),
            Self::Fixed(value) => {
                let value: Scalar = serde_json::from_value(context.resolve(value)?)
                    .map_err(|_| Refusal::new("Give a single value, or an expression as {expr: …}"))?;

                Ok(value.literal())
            }
        }
    }

    fn expression(&self) -> Option<String> {
        match self {
            Self::Computed(computed) => Some(computed.expr.clone()),
            Self::Fixed(_) => None,
        }
    }
}

impl Step for Case {
    fn build(&self, rows: Rows, kit: &Kit<'_>) -> Result<Rows, Refusal> {
        let mut sql = String::from("CASE");

        for branch in &self.when {
            let (condition, value) = (kit.context.render(&branch.condition)?, branch.then.sql(kit.context)?);
            sql.push_str(&format!(" WHEN {condition} THEN {value}"));
        }

        sql.push_str(&format!(" ELSE {} END", self.otherwise.sql(kit.context)?));

        computed(rows, &[(self.into.clone(), sql)], kit)
    }

    fn expressions(&self) -> Vec<(String, String)> {
        let branches = self.when.iter().enumerate();
        let mut found: Vec<_> = branches
            .clone()
            .map(|(index, branch)| (format!("when.{index}.if"), branch.condition.clone()))
            .collect();
        found.extend(
            branches.filter_map(|(index, branch)| Some((format!("when.{index}.then.expr"), branch.then.expression()?))),
        );
        found.extend(
            self.otherwise
                .expression()
                .map(|expression| ("otherwise.expr".to_owned(), expression)),
        );
        found
    }
}
