use std::sync::Arc;

use polars::frame::PivotColumnNaming;
use polars::prelude::*;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};
use serde_json::Value;

use super::fields::{ColumnName, Heading};
use super::fill_null::fixed;
use super::join::columns;
use super::pick::named;
use super::{Kit, Step};
use crate::Refusal;
use crate::trace::{Rows, text, texts};

/// Turns the values of a column into columns.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct Pivot {
    /// The column whose values become columns.
    on: String,
    /// The values to turn into columns. Empty finds them in the data, so the columns are known after a build.
    #[serde(default)]
    #[schemars(with = "Vec<Heading>")]
    on_columns: Vec<Value>,
    #[schemars(with = "Vec<ColumnName>", length(min = 1))]
    index: Vec<String>,
    /// What fills the new columns.
    values: Values,
    /// What becomes of several values. A list gives a set of columns for each.
    #[serde(default)]
    aggregate: Aggregates,
}

#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
#[serde(untagged)]
enum Values {
    One(#[schemars(with = "ColumnName")] String),
    Many(#[schemars(with = "Vec<ColumnName>", length(min = 1))] Vec<String>),
}

#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
#[serde(untagged)]
enum Aggregates {
    One(Aggregate),
    Many(Vec<Aggregate>),
}

#[derive(Clone, Copy, Debug, Default, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "snake_case")]
enum Aggregate {
    #[default]
    First,
    Last,
    Min,
    Max,
    Sum,
    Mean,
    Median,
    Len,
}

impl Default for Aggregates {
    fn default() -> Self {
        Self::One(Aggregate::First)
    }
}

impl Aggregate {
    fn polars(self) -> (Expr, &'static str) {
        match self {
            Self::First => (element().first(), "first"),
            Self::Last => (element().last(), "last"),
            Self::Min => (element().min(), "min"),
            Self::Max => (element().max(), "max"),
            Self::Sum => (element().sum(), "sum"),
            Self::Mean => (element().mean(), "mean"),
            Self::Median => (element().median(), "median"),
            Self::Len => (element().len(), "len"),
        }
    }
}

impl Step for Pivot {
    fn settled(&self) -> bool {
        !self.on_columns.is_empty()
    }

    fn build(&self, rows: Rows, kit: &Kit<'_>) -> Result<Rows, Refusal> {
        let wanted = match (kit.written, self.on_columns.is_empty()) {
            (true, _) => Series::new_empty("on".into(), &DataType::String),
            (false, true) => distinct(&rows, &self.on)?,
            (false, false) => self.wanted(&rows)?,
        };
        let shown = if self.on_columns.is_empty() {
            format!("ds.distinct({}, {})", rows.code, text(&self.on))
        } else {
            let values: Result<Vec<_>, _> = self.on_columns.iter().map(|value| Ok(fixed(value)?.1)).collect();
            format!(
                "[{}]",
                values.map_err(|error: Refusal| error.at("on_columns"))?.join(", ")
            )
        };

        match &self.aggregate {
            Aggregates::One(aggregate) => Ok(self.table(rows, &wanted, &shown, *aggregate)),
            Aggregates::Many(aggregates) => {
                let mut tables = aggregates.iter().map(|aggregate| {
                    let suffix = format!("_{}", aggregate.polars().1);
                    let others = Expr::Selector(Selector::Wildcard - named(&self.index, true))
                        .name()
                        .suffix(&suffix);
                    let code = format!(
                        "pl.col({0}), pl.exclude({0}).name.suffix('{suffix}')",
                        texts(&self.index)
                    );

                    self.table(rows.clone(), &wanted, &shown, *aggregate)
                        .call("select", &code, |frame| {
                            frame.select([columns(&self.index), vec![others]].concat())
                        })
                });
                let first = tables
                    .next()
                    .ok_or_else(|| Refusal::new("aggregate is empty. Give at least one").at("aggregate"))?;

                tables.try_fold(first, |first, other| {
                    let code = format!(
                        "{}.join({}, on={}, how='left', nulls_equal=True, maintain_order='left')",
                        first.code,
                        other.code,
                        texts(&self.index)
                    );
                    let builder = first
                        .frame
                        .join_builder()
                        .with(other.frame)
                        .on(columns(&self.index))
                        .how(JoinType::Left);

                    Ok(Rows::new(
                        builder
                            .join_nulls(true)
                            .maintain_order(MaintainOrderJoin::Left)
                            .finish()?,
                        code,
                    ))
                })
            }
        }
    }
}

impl Pivot {
    fn table(&self, rows: Rows, wanted: &Series, shown: &str, aggregate: Aggregate) -> Rows {
        let (values, values_code) = match &self.values {
            Values::One(name) => (named(std::slice::from_ref(name), true), text(name)),
            Values::Many(names) => (named(names, true), texts(names)),
        };
        let (aggregate, word) = aggregate.polars();
        let arguments = format!(
            "{}, on_columns={shown}, index={}, values={values_code}, aggregate_function='{word}', maintain_order=True",
            text(&self.on),
            texts(&self.index)
        );
        let wanted = Arc::new(wanted.clone().with_name(self.on.as_str().into()).into_frame());
        let (on, index) = (named(std::slice::from_ref(&self.on), true), named(&self.index, true));

        rows.call("pivot", &arguments, |frame| {
            frame.pivot(
                on,
                wanted,
                index,
                values,
                aggregate,
                true,
                "_".into(),
                PivotColumnNaming::default(),
            )
        })
    }

    /// The values that were named, as the type of the column.
    fn wanted(&self, rows: &Rows) -> Result<Series, Refusal> {
        let schema = rows.frame.clone().collect_schema()?;
        let kind = schema.try_get(&self.on)?.clone();
        let texts: Vec<_> = self
            .on_columns
            .iter()
            .map(|value| value.as_str().map_or_else(|| value.to_string(), ToOwned::to_owned))
            .collect();

        if kind == DataType::Boolean {
            return Ok(Series::new(
                "on".into(),
                texts.iter().map(|text| text == "true").collect::<Vec<_>>(),
            ));
        }

        Ok(Series::new("on".into(), texts).strict_cast(&kind)?)
    }
}

/// The different values of a column, sorted, for a table that gets a column for each of them.
pub fn distinct(rows: &Rows, column: &str) -> Result<Series, Refusal> {
    const MOST: usize = 500;

    let found = rows
        .frame
        .clone()
        .select([col(column).drop_nulls().unique().sort(SortOptions::default())])
        .collect()?
        .column(column)?
        .as_materialized_series()
        .clone();

    if found.len() > MOST {
        let count = found.len();
        return Err(Refusal::new(format!(
            "{column} has {count} different values, and at most {MOST} can become columns"
        )));
    }

    Ok(found)
}
