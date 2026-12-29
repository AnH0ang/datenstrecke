use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use super::fields::Order;
use super::{Kit, Step, order};
use crate::Refusal;
use crate::trace::Rows;

/// Terms such as `spend DESC NULLS LAST`.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
pub struct Sort(
    #[serde(deserialize_with = "order::terms")]
    #[schemars(with = "Order")]
    Vec<String>,
);

impl Step for Sort {
    fn build(&self, rows: Rows, _: &Kit<'_>) -> Result<Rows, Refusal> {
        let order = order::read(&self.0);

        Ok(rows.call("sort", &order.code, |frame| frame.sort(order.columns, order.options)))
    }
}
