use polars::prelude::*;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use super::fields::{ColumnName, NewColumn};
use super::{Kit, Step};
use crate::Refusal;
use crate::trace::{Rows, Term, texts};

/// Sorts numbers into a few ranges.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct Bin {
    #[schemars(with = "ColumnName")]
    column: String,
    /// Where one bin ends and the next one starts.
    edges: Option<Vec<f64>>,
    /// A number of bins that are equally wide.
    #[schemars(range(min = 2))]
    equal: Option<usize>,
    /// A number of bins that hold equally many rows, such as 4 for quartiles.
    #[schemars(range(min = 2))]
    quantiles: Option<usize>,
    /// A name for each bin, from the lowest one on.
    labels: Option<Vec<String>>,
    /// The column that gets the name of the bin.
    #[schemars(with = "NewColumn")]
    into: String,
}

impl Step for Bin {
    fn build(&self, rows: Rows, _: &Kit<'_>) -> Result<Rows, Refusal> {
        let (column, names) = (Term::column(&self.column), self.names()?);
        let labels = Some(names.iter().map(String::as_str).collect::<Vec<_>>());
        let shown = texts(&names);
        let binned = match (&self.edges, self.equal, self.quantiles) {
            (Some(edges), None, None) => {
                column.call("bin_intervals", &format!("{edges:?}, labels={shown}"), |column| {
                    column.cut(edges.clone(), labels, true, false)
                })
            }
            (None, Some(count), None) => column.call("bin_intervals", &format!("{count}, labels={shown}"), |column| {
                equally_wide(column, &names)
            }),
            (None, None, Some(count)) => column.call("bin_quantiles", &format!("{count}, labels={shown}"), |column| {
                equally_full(&column, &names)
            }),
            _ => return Err(Refusal::new("Give one of edges, equal or quantiles")),
        };

        Ok(rows.with_columns(&[binned
            .call("cast", "pl.String", |bin| bin.cast(DataType::String))
            .alias(&self.into)]))
    }
}

impl Bin {
    fn count(&self) -> usize {
        self.edges
            .as_ref()
            .map(|edges| edges.len() + 1)
            .or(self.equal)
            .or(self.quantiles)
            .unwrap_or_default()
    }

    /// The labels, or else what the edges say. Bins without edges are numbered from 1.
    fn names(&self) -> Result<Vec<String>, Refusal> {
        if let Some(labels) = &self.labels {
            if labels.len() != self.count() {
                return Err(Refusal::new(format!(
                    "There are {} bins and {} labels",
                    self.count(),
                    labels.len()
                )));
            }

            return Ok(labels.clone());
        }

        match self.edges.as_deref() {
            Some([]) => Err(Refusal::new("Give the edges in ascending order")),
            Some(edges) if edges.windows(2).any(|pair| pair[0] >= pair[1]) => {
                Err(Refusal::new("Give the edges in ascending order"))
            }
            Some(edges @ ([first, .., last] | [first @ last])) => {
                let between = edges.windows(2).map(|pair| format!("{} to {}", pair[0], pair[1]));

                Ok([format!("under {first}")]
                    .into_iter()
                    .chain(between)
                    .chain([format!("{last} and over")])
                    .collect())
            }
            None => Ok((1..=self.count()).map(|number| number.to_string()).collect()),
        }
    }
}

/// The bin of each number, when all bins hold equally many rows. Equal numbers always share a bin.
fn equally_full(column: &Expr, names: &[String]) -> Expr {
    let sorted = column.clone().drop_nulls().sort(SortOptions::default());
    let last = column.clone().count().cast(DataType::Int64) - lit(1);
    let count = i64::try_from(names.len()).unwrap_or(i64::MAX);
    let passed = (1..count).fold(lit(0u32), |passed, bin| {
        let edge = sorted
            .clone()
            .get((last.clone() * lit(bin)).floor_div(lit(count)), true);

        passed + column.clone().gt_eq(edge).cast(DataType::UInt32)
    });

    named(passed, names)
}

/// The bin of each number, when all bins between the smallest and the largest one are equally wide.
#[expect(clippy::cast_precision_loss, reason = "nobody asks for so many bins")]
fn equally_wide(column: Expr, names: &[String]) -> Expr {
    let count = names.len();
    let (low, high) = (column.clone().min(), column.clone().max());
    let place = ((column - low.clone()).true_div(high - low) * lit(count as f64))
        .floor()
        .clip(lit(0), lit(i32::try_from(count).unwrap_or(i32::MAX) - 1));

    named(place.cast(DataType::UInt32), names)
}

fn named(place: Expr, names: &[String]) -> Expr {
    lit(Series::new("bins".into(), names)).gather(place, false)
}
