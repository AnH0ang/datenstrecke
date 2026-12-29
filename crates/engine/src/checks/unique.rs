use polars::prelude::*;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use super::{Found, Rule, Subject, Verdict, count, float};
use crate::Refusal;
use crate::expression::Context;
use crate::numbers::counted;
use crate::ops::fields::ColumnName;

/// The listed columns identify each row.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
pub struct Unique(#[schemars(with = "Vec<ColumnName>", length(min = 1))] Vec<String>);

impl Unique {
    fn key(&self) -> Expr {
        as_struct(self.0.iter().map(|column| col(column.as_str())).collect())
    }
}

impl Rule for Unique {
    fn aggregate(&self, _: &str) -> Vec<(String, Expr)> {
        let distinct = self.key().n_unique().cast(DataType::Int64);

        vec![("repeated".to_owned(), len().cast(DataType::Int64) - distinct)]
    }

    fn verdict(&self, found: &Found, _: &Subject<'_>) -> Result<Verdict, Refusal> {
        let repeated = count(found, "repeated");
        let detail = if repeated > 0 {
            format!("{} an earlier key", counted(repeated, "row repeats", "rows repeat"))
        } else {
            String::new()
        };

        Ok(Verdict::of(repeated == 0, detail).with(float(repeated)))
    }

    fn violations(&self, frame: LazyFrame, _: &Context) -> Result<Option<LazyFrame>, Refusal> {
        let columns: Vec<PlSmallStr> = self.0.iter().map(|column| column.as_str().into()).collect();

        Ok(Some(
            frame
                .filter(self.key().is_duplicated())
                .sort(columns, SortMultipleOptions::default()),
        ))
    }
}
