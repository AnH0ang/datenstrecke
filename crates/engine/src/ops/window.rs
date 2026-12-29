use indexmap::IndexMap;
use polars::prelude::*;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use super::fields::{AnyOrder, ColumnName};
use super::join::columns;
use super::outliers::over;
use super::pick::named;
use super::top::numbered;
use super::{Kit, Step, order};
use crate::Refusal;
use crate::trace::{Rows, Term, texts};

/// Computes from other rows of the group, and keeps every row.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct Window {
    /// Columns that form a group. Empty takes all rows as one.
    #[serde(default)]
    #[schemars(with = "Vec<ColumnName>")]
    by: Vec<String>,
    /// The order of the rows. Empty leaves them as they are.
    #[serde(default, deserialize_with = "order::terms")]
    #[schemars(with = "AnyOrder")]
    order: Vec<String>,
    /// New column to what it holds.
    #[schemars(extend("minProperties" = 1))]
    add: IndexMap<String, Holding>,
}

/// One new column of a window.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
struct Holding {
    function: Function,
    /// What it is computed from. A number of rows needs none.
    #[schemars(with = "Option<ColumnName>")]
    column: Option<String>,
    /// How many rows back or ahead, or how many rows a moving value covers.
    #[schemars(range(min = 1))]
    rows: Option<usize>,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "snake_case")]
enum Function {
    RowNumber,
    Rank,
    DenseRank,
    Lag,
    Lead,
    Difference,
    RunningSum,
    RunningMean,
    RunningMin,
    RunningMax,
    MovingSum,
    MovingMean,
    MovingMin,
    MovingMax,
    Sum,
    Mean,
    Min,
    Max,
    Count,
    Share,
}

impl Step for Window {
    fn build(&self, rows: Rows, _: &Kit<'_>) -> Result<Rows, Refusal> {
        let order = order::read(&self.order);
        let terms: Vec<_> = self
            .add
            .iter()
            .map(|(name, holding)| {
                let term = holding
                    .term(&self.by, &order.columns)
                    .map_err(|error| error.at(format!("add.{name}")))?;

                Ok(term.alias(name))
            })
            .collect::<Result<_, Refusal>>()?;

        if order.columns.is_empty() {
            return Ok(rows.with_columns(&terms));
        }

        Ok(rows
            .call("with_row_index", "'__row'", |frame| frame.with_row_index("__row", None))
            .call("sort", &order.code, |frame| frame.sort(order.columns, order.options))
            .with_columns(&terms)
            .call("sort", "'__row'", |frame| {
                frame.sort(["__row"], SortMultipleOptions::default())
            })
            .call("drop", "'__row'", |frame| frame.drop(named(&["__row"], true))))
    }
}

impl Holding {
    /// The value, for rows that are sorted already.
    fn term(&self, by: &[String], order: &[String]) -> Result<Term, Refusal> {
        let needs = |what: &str| Refusal::new(format!("{:?} needs {what}", self.function).to_lowercase());
        let column = || {
            self.column
                .as_deref()
                .map(Term::column)
                .ok_or_else(|| needs("a column"))
        };
        let rows = self.rows.unwrap_or(1);
        let shift = |term: Term, by: i64| term.call("shift", &by.to_string(), |column| column.shift(lit(by)));
        let back = i64::try_from(rows).unwrap_or(i64::MAX);
        let filled = |term: Term| {
            term.call("forward_fill", "", |column| {
                column.fill_null_with_strategy(FillNullStrategy::Forward(None))
            })
        };
        let ranked = || {
            if order.is_empty() {
                Err(Refusal::new("A rank needs order, which says what is ranked"))
            } else {
                Ok(())
            }
        };

        let found = match self.function {
            Function::RowNumber => Term::new(numbered().expr + lit(1), format!("({} + 1)", numbered().code)),
            Function::Rank => {
                ranked()?;
                // Rows that are equal in the order follow each other, and all get the number of the first one...
                let within: Vec<_> = by.iter().chain(order).cloned().collect();
                let (place, first) = (over(numbered(), by)?, over(numbered(), &within)?);

                return Ok(Term::new(
                    place.expr - first.expr + lit(1),
                    format!("({} - {} + 1)", place.code, first.code),
                ));
            }
            Function::DenseRank => {
                ranked()?;
                let runs = as_struct(columns(order)).rle_id() + lit(1);

                Term::new(runs, format!("(pl.struct({}).rle_id() + 1)", texts(order)))
            }
            Function::Lag => shift(column()?, back),
            Function::Lead => shift(column()?, -back),
            Function::Difference => column()?.combine("-", shift(column()?, back), |now, before| now - before),
            Function::RunningSum => filled(column()?.call("cum_sum", "", |column| column.cum_sum(false))),
            Function::RunningMin => filled(column()?.call("cum_min", "", |column| column.cum_min(false))),
            Function::RunningMax => filled(column()?.call("cum_max", "", |column| column.cum_max(false))),
            Function::RunningMean => {
                let (sum, count) = (
                    column()?.call("cum_sum", "", |column| column.cum_sum(false)),
                    column()?.call("cum_count", "", |column| column.cum_count(false)),
                );
                filled(sum.combine("/", count, Expr::true_div))
            }
            Function::MovingSum | Function::MovingMean | Function::MovingMin | Function::MovingMax => {
                let window_size = self
                    .rows
                    .ok_or_else(|| needs("rows, the number of rows that it covers"))?;
                let options = RollingOptionsFixedWindow {
                    window_size,
                    min_samples: 1,
                    ..Default::default()
                };
                let arguments = format!("window_size={window_size}, min_samples=1");

                match self.function {
                    Function::MovingSum => {
                        column()?.call("rolling_sum", &arguments, |column| column.rolling_sum(options))
                    }
                    Function::MovingMean => {
                        column()?.call("rolling_mean", &arguments, |column| column.rolling_mean(options))
                    }
                    Function::MovingMin => {
                        column()?.call("rolling_min", &arguments, |column| column.rolling_min(options))
                    }
                    _ => column()?.call("rolling_max", &arguments, |column| column.rolling_max(options)),
                }
            }
            Function::Sum => column()?.call("sum", "", Expr::sum),
            Function::Mean => column()?.call("mean", "", Expr::mean),
            Function::Min => column()?.call("min", "", Expr::min),
            Function::Max => column()?.call("max", "", Expr::max),
            Function::Count => Term::new(len(), "pl.len()"),
            Function::Share => column()?.combine("/", column()?.call("sum", "", Expr::sum), Expr::true_div),
        };

        over(found, by)
    }
}
