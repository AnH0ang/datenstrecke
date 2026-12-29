use std::sync::Arc;

use polars::frame::PivotColumnNaming;
use polars::prelude::*;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use super::fields::{ColumnName, NewColumn};
use super::pick::named;
use super::pivot::distinct;
use super::{Kit, Step};
use crate::Refusal;
use crate::trace::{Rows, text, texts};

/// Swaps rows and columns.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct Transpose {
    /// The column whose values become the names of the new columns.
    #[schemars(with = "ColumnName")]
    names: String,
    /// Those values. Empty finds them in the data, so the columns are known after a build.
    #[serde(default)]
    columns: Vec<String>,
    /// The column that gets the old names.
    #[serde(default = "column")]
    #[schemars(with = "NewColumn")]
    into: String,
}

fn column() -> String {
    "column".to_owned()
}

impl Step for Transpose {
    fn settled(&self) -> bool {
        !self.columns.is_empty()
    }

    fn build(&self, rows: Rows, kit: &Kit<'_>) -> Result<Rows, Refusal> {
        let wanted = if self.columns.is_empty() && !kit.written {
            distinct(&rows, &self.names)?
        } else {
            Series::new("on".into(), &self.columns)
        };
        let shown = if self.columns.is_empty() {
            format!("ds.distinct({}, {})", rows.code, text(&self.names))
        } else {
            texts(&self.columns)
        };
        let names = named(std::slice::from_ref(&self.names), true);
        let turned = rows.call(
            "unpivot",
            &format!(
                "index={}, variable_name={}, value_name='__value'",
                text(&self.names),
                text(&self.into)
            ),
            |frame| {
                frame.unpivot(UnpivotArgsDSL {
                    on: None,
                    index: names.clone(),
                    variable_name: Some(self.into.as_str().into()),
                    value_name: Some("__value".into()),
                })
            },
        );
        let wanted = Arc::new(wanted.with_name(self.names.as_str().into()).into_frame());
        let arguments = format!(
            "{}, on_columns={shown}, index={}, values='__value', aggregate_function='first', maintain_order=True",
            text(&self.names),
            text(&self.into)
        );

        Ok(turned.call("pivot", &arguments, |frame| {
            let (index, values) = (named(std::slice::from_ref(&self.into), true), named(&["__value"], true));
            frame.pivot(
                names,
                wanted,
                index,
                values,
                element().first(),
                true,
                "_".into(),
                PivotColumnNaming::default(),
            )
        }))
    }
}
