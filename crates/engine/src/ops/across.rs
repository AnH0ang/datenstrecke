use polars::prelude::Expr;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use super::Step;
use super::fields::Expression;
use super::kit::{Kit, computed};
use super::pick::Chosen;
use crate::Refusal;
use crate::expression::quoted;
use crate::trace::{Rows, text};

/// Computes the same expression for many columns.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct Across {
    /// The columns to compute it for.
    columns: Chosen,
    /// An expression in which `{column}` stands for the column.
    #[schemars(with = "Expression")]
    expression: String,
    /// The name of each result. `{column}` alone replaces the column.
    #[serde(default = "same_name")]
    name: String,
}

fn same_name() -> String {
    "{column}".to_owned()
}

impl Step for Across {
    fn build(&self, rows: Rows, kit: &Kit<'_>) -> Result<Rows, Refusal> {
        let expression = kit.context.render(&self.expression)?;
        let code = format!(
            "{}.pipe(ds.across, {}, {}, name={})",
            rows.code,
            self.columns.each().code,
            text(&expression),
            text(&self.name)
        );

        if kit.written {
            return Ok(Rows { code, ..rows });
        }

        let found = rows
            .frame
            .clone()
            .select([Expr::Selector(self.columns.selector().0)])
            .collect_schema()?;
        let columns: Vec<_> = found
            .iter_names()
            .map(|column| {
                (
                    self.name.replace("{column}", column),
                    expression.replace("{column}", &quoted(column)),
                )
            })
            .collect();

        Ok(Rows {
            code,
            ..computed(rows, &columns, kit)?
        })
    }
}
