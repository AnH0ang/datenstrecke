use std::collections::HashSet;

use polars::prelude::*;
use rayon::prelude::*;
use serde::{Deserialize, Serialize};

use super::Found;
use crate::Refusal;
use crate::learning::features::is_number;
use crate::names::column_missing;

/// Rows that the relations are measured on. Of more, every second or tenth is taken.
const ROWS: u64 = 100_000;
/// Columns that are compared with each other. One target is compared with every column.
const COLUMNS: usize = 30;
/// Values that a column of text can have. With more of them, such as names, it seems related to everything.
const VALUES: usize = 50;

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize)]
#[serde(rename_all = "snake_case")]
enum Measure {
    Pearson,
    CorrelationRatio,
    CramersV,
}

/// How strongly two columns go together: 0 is not at all, and 1 or -1 completely.
#[derive(Serialize)]
struct Relation {
    a: String,
    b: String,
    measure: Measure,
    /// `None` if it cannot be told, for example because one of the two never changes.
    value: Option<f64>,
}

#[derive(Serialize)]
struct Answer {
    columns: Vec<String>,
    /// Columns that cannot be compared: nested ones, and text with too many values.
    skipped: Vec<String>,
    relations: Vec<Relation>,
    rows: usize,
    total: u64,
}

/// How the columns of a dataset go together, pair by pair or for one target.
///
/// Numbers are compared by the correlation of Pearson, categories by the V of Cramér, and a category with a number by
/// the correlation ratio: the share of the spread that the groups explain, as a root.
#[derive(Clone, Debug, Default, PartialEq, Eq, Serialize, Deserialize)]
#[serde(default)]
pub struct Relations {
    pub target: String,
}

impl Relations {
    pub fn explore(&self, mut frame: LazyFrame) -> Result<Found, Refusal> {
        let schema = frame.collect_schema()?;

        if !self.target.is_empty() && !schema.contains(&self.target) {
            let columns: Vec<_> = schema.iter_names().map(polars::prelude::PlSmallStr::as_str).collect();

            return Err(Refusal::new(column_missing(&self.target, &columns)));
        }

        let total: u64 = frame
            .clone()
            .select([len()])
            .collect()?
            .column("len")?
            .get(0)?
            .extract()
            .unwrap_or_default();
        let every = usize::try_from(total / ROWS).unwrap_or(1).max(1);
        // True is 1, and a time is its distance from 1970.
        let countable = |kind: &DataType| is_number(kind) || kind.is_temporal() || *kind == DataType::Boolean;
        let textual =
            |kind: &DataType| matches!(kind, DataType::String | DataType::Categorical(..) | DataType::Enum(..));
        let columns: Vec<_> = schema
            .iter()
            .filter_map(|(name, kind)| {
                let column = if every > 1 {
                    col(name.clone()).gather_every(every, 0)
                } else {
                    col(name.clone())
                };

                if countable(kind) {
                    Some(column.to_physical().cast(DataType::Float64).fill_nan(lit(NULL)))
                } else {
                    textual(kind).then(|| column.cast(DataType::String))
                }
            })
            .collect();
        let data = frame.select(columns).collect()?;
        let mut groups = HashSet::new();

        for column in data
            .columns()
            .iter()
            .filter(|column| *column.dtype() == DataType::String)
        {
            if column.n_unique()? <= VALUES {
                groups.insert(column.name().to_string());
            }
        }

        let usable = |name: &PlSmallStr, kind: &DataType| countable(kind) || groups.contains(name.as_str());
        let (mut compared, skipped): (Vec<_>, Vec<_>) = schema.iter().partition(|(name, kind)| usable(name, kind));

        if !self.target.is_empty() && !compared.iter().any(|(name, _)| name.as_str() == self.target) {
            let message = format!(
                "{} has too many different values to compare other columns with",
                self.target
            );

            return Err(Refusal::new(message));
        }

        if self.target.is_empty() {
            compared.truncate(COLUMNS);
        }

        let compared: Vec<String> = compared.into_iter().map(|(name, _)| name.to_string()).collect();
        let pairs: Vec<(&str, &str)> = if self.target.is_empty() {
            let after = |place: usize| compared[place + 1..].iter();
            compared
                .iter()
                .enumerate()
                .flat_map(|(place, a)| after(place).map(move |b| (a.as_str(), b.as_str())))
                .collect()
        } else {
            compared
                .iter()
                .filter(|name| **name != self.target)
                .map(|name| (self.target.as_str(), name.as_str()))
                .collect()
        };
        let relations = pairs
            .into_par_iter()
            .map(|(a, b)| relation(&data, a, b, &groups))
            .collect::<PolarsResult<_>>()?;

        Found::of(&Answer {
            columns: compared,
            skipped: skipped.into_iter().map(|(name, _)| name.to_string()).collect(),
            relations,
            rows: data.height(),
            total,
        })
    }
}

fn relation(data: &DataFrame, a: &str, b: &str, groups: &HashSet<String>) -> PolarsResult<Relation> {
    let both = data.select([a, b])?.drop_nulls::<String>(None)?;
    let (measure, value) = match (groups.contains(a), groups.contains(b)) {
        (true, true) => (Measure::CramersV, cramers_v(&both, a, b)?),
        (true, false) => (Measure::CorrelationRatio, correlation_ratio(&both, a, b)?),
        (false, true) => (Measure::CorrelationRatio, correlation_ratio(&both, b, a)?),
        (false, false) => (Measure::Pearson, number(&both, pearson_corr(col(a), col(b)))?),
    };
    let known = value
        .filter(|value| value.abs() <= 1.000_001)
        .map(|value| (value * 1e4).round_ties_even() / 1e4);

    Ok(Relation {
        a: a.to_owned(),
        b: b.to_owned(),
        measure,
        value: known,
    })
}

/// The one number that an aggregation gives.
fn number(data: &DataFrame, value: Expr) -> PolarsResult<Option<f64>> {
    Ok(data
        .clone()
        .lazy()
        .select([value.alias("value")])
        .collect()?
        .column("value")?
        .get(0)?
        .extract())
}

/// The root of the share of the variance that lies between the groups.
fn correlation_ratio(data: &DataFrame, group: &str, value: &str) -> PolarsResult<Option<f64>> {
    let Some(mean) = number(data, col(value).mean())? else {
        return Ok(None);
    };
    let spread = number(data, (col(value) - lit(mean)).pow(lit(2)).sum())?.filter(|spread| *spread > 0.0);
    let Some(spread) = spread else { return Ok(None) };
    let parts = data
        .clone()
        .lazy()
        .group_by([col(group)])
        .agg([len().alias("n"), col(value).mean().alias("mean")]);
    let between = number(
        &parts.collect()?,
        (col("n") * (col("mean") - lit(mean)).pow(lit(2))).sum(),
    )?;

    Ok(between.map(|between| (between / spread).sqrt()))
}

/// The chi-squared statistic of the two columns, on a scale from 0 to 1.
///
/// With the correction of Bergsma. Without it, two unrelated columns with many values seem to be related.
#[expect(clippy::cast_precision_loss, reason = "there are not that many rows")]
fn cramers_v(data: &DataFrame, a: &str, b: &str) -> PolarsResult<Option<f64>> {
    let rows = data.height() as f64;
    let cells = data
        .clone()
        .lazy()
        .group_by([col(a), col(b)])
        .agg([len().alias("n")])
        .collect()?
        .lazy();
    let sums = |name: &str, total: &str| {
        cells
            .clone()
            .group_by([col(name)])
            .agg([col("n").sum().alias(total)])
            .collect()
    };
    let (of_a, of_b) = (sums(a, "of_a")?, sums(b, "of_b")?);
    let (width, height) = (of_a.height() as f64, of_b.height() as f64);

    if width < 2.0 || height < 2.0 {
        return Ok(None);
    }

    // Pairs of values that never occur have no row here, and would add nothing to the sum.
    let table = cells
        .join(of_a.lazy(), [col(a)], [col(a)], JoinArgs::new(JoinType::Inner))?
        .join(of_b.lazy(), [col(b)], [col(b)], JoinArgs::new(JoinType::Inner))?
        .collect()?;
    let expected = (col("of_a") * col("of_b")).cast(DataType::Float64) / lit(rows);
    let sum = number(&table, (col("n").cast(DataType::Float64).pow(lit(2)) / expected).sum())?.unwrap_or_default();
    let phi = (sum / rows - 1.0 - (width - 1.0) * (height - 1.0) / (rows - 1.0)).max(0.0);
    let corrected = |size: f64| size - (size - 1.0).powi(2) / (rows - 1.0);
    let smallest = corrected(width).min(corrected(height)) - 1.0;

    Ok((smallest > 0.0).then(|| (phi / smallest).sqrt().min(1.0)))
}
