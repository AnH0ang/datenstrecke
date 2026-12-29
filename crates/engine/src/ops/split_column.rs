use polars::prelude::*;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use super::fields::{ColumnName, NewColumn};
use super::{Kit, Step};
use crate::Refusal;
use crate::trace::{Rows, Term, text};

/// Divides a text into columns. The last one gets all that is left.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct SplitColumn {
    #[schemars(with = "ColumnName")]
    column: String,
    /// The text between two parts, such as a comma.
    #[schemars(length(min = 1))]
    by: String,
    /// A new column for each part.
    #[schemars(with = "Vec<NewColumn>", length(min = 2))]
    into: Vec<String>,
}

impl Step for SplitColumn {
    fn build(&self, rows: Rows, _: &Kit<'_>) -> Result<Rows, Refusal> {
        let count = self.into.len();
        let parts = Term::column(&self.column).call("str.splitn", &format!("{}, {count}", text(&self.by)), |column| {
            column.str().splitn(lit(self.by.as_str()), count)
        });
        let terms: Vec<_> = self
            .into
            .iter()
            .enumerate()
            .map(|(index, name)| {
                let field = format!("field_{index}");
                parts
                    .clone()
                    .call("struct.field", &text(&field), |parts| {
                        parts.struct_().field_by_name(&field)
                    })
                    .alias(name)
            })
            .collect();

        Ok(rows.with_columns(&terms))
    }
}
