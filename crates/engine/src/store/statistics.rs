//! What a snapshot records about each of its columns.

use std::collections::HashMap;

use num_traits::NumCast;
use polars::polars_utils::float::IsFloat;
use polars::prelude::*;
use serde::{Deserialize, Serialize};
use serde_json::Value;

use crate::learning::features::is_number;
use crate::numbers::general;
use crate::types;

/// Up to this many rows everything is exact. Above it, distinct values and quantiles are estimates.
const EXACT: u64 = 1_000_000;
const BINS: i32 = 20;
const QUANTILES: [(&str, f64); 5] = [
    ("q05", 0.05),
    ("q25", 0.25),
    ("median", 0.5),
    ("q75", 0.75),
    ("q95", 0.95),
];

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct Bin {
    pub label: String,
    pub count: u64,
}

#[derive(Clone, Debug, Default, PartialEq, Serialize, Deserialize)]
#[serde(default)]
pub struct ColumnStats {
    pub name: String,
    #[serde(rename = "type")]
    pub kind: String,
    pub nulls: u64,
    pub distinct: Option<u64>,
    /// A number, or a text for anything else.
    pub min: Value,
    pub max: Value,
    pub mean: Option<f64>,
    pub std: Option<f64>,
    pub zeros: Option<u64>,
    pub q05: Option<f64>,
    pub q25: Option<f64>,
    pub median: Option<f64>,
    pub q75: Option<f64>,
    pub q95: Option<f64>,
    /// Values further from the middle half than 1.5 times its width. None where the middle half is one value.
    pub outliers: Option<u64>,
    pub histogram: Vec<Bin>,
}

/// What a snapshot says about its columns, from four scans, however many columns there are.
pub fn statistics(frame: &LazyFrame, rows: u64) -> PolarsResult<Vec<ColumnStats>> {
    let schema = frame.clone().collect_schema()?;

    if schema.is_empty() {
        return Ok(Vec::new());
    }

    // Columns can have any name, so their values are found by their place.
    let wanted: Vec<_> = schema
        .iter()
        .enumerate()
        .flat_map(|(place, (name, kind))| numbers(place, name, kind, rows))
        .collect();
    let found = Row(frame
        .clone()
        .select(wanted)
        .collect_with_engine(Engine::Streaming)?
        .unwrap_single());
    let mut columns: Vec<_> = schema
        .iter()
        .enumerate()
        .map(|(place, (name, kind))| ColumnStats {
            name: name.to_string(),
            kind: types::name(kind),
            nulls: found.number(place, "nulls").unwrap_or_default(),
            distinct: found.number(place, "distinct"),
            min: found.value(place, "min"),
            max: found.value(place, "max"),
            mean: found.number(place, "mean"),
            std: found.number(place, "std"),
            zeros: found.number(place, "zeros"),
            ..ColumnStats::default()
        })
        .collect();

    quantiles(frame, &schema, rows, &mut columns)?;
    outliers(frame, &schema, &mut columns)?;
    histograms(frame, &schema, &found, &mut columns)?;

    Ok(columns)
}

/// The one row of an aggregation.
struct Row(DataFrame);

impl Row {
    fn get(&self, place: usize, what: &str) -> Option<AnyValue<'_>> {
        self.0.column(&format!("{place}.{what}")).ok()?.get(0).ok()
    }

    fn number<T: NumCast + IsFloat>(&self, place: usize, what: &str) -> Option<T> {
        self.get(place, what)?.extract()
    }

    /// A value as JSON can hold it.
    fn value(&self, place: usize, what: &str) -> Value {
        match self.get(place, what) {
            None | Some(AnyValue::Null) => Value::Null,
            Some(value) if value.get_str().is_some() => value.get_str().into(),
            Some(value) if value.is_integer() => value
                .extract::<i64>()
                .map_or_else(|| value.to_string().into(), Into::into),
            Some(value) if value.is_primitive_numeric() || matches!(value, AnyValue::Decimal(..)) => {
                value.extract::<f64>().map_or(Value::Null, Into::into)
            }
            Some(value) => value.to_string().into(),
        }
    }
}

/// What can be computed for a type.
fn numbers(place: usize, name: &PlSmallStr, kind: &DataType, rows: u64) -> Vec<Expr> {
    let column = || col(name.clone());
    let named = |value: Expr, what: &str| value.alias(format!("{place}.{what}"));
    let mut found = vec![named(column().null_count(), "nulls")];

    if !kind.is_nested() {
        let distinct = if rows <= EXACT {
            column().n_unique()
        } else {
            column().approx_n_unique()
        };
        found.push(named(distinct, "distinct"));
    }

    if is_number(kind) || kind.is_temporal() || *kind == DataType::String {
        found.extend([named(column().min(), "min"), named(column().max(), "max")]);
    }

    if is_number(kind) {
        found.extend([
            named(column().mean(), "mean"),
            named(column().std(1), "std"),
            named(column().eq(lit(0)).sum(), "zeros"),
        ]);
    }

    found
}

/// A column of numbers as floats, with null for what is no number.
fn decimal(name: &str) -> Expr {
    col(name).cast(DataType::Float64).fill_nan(lit(NULL))
}

/// The quantiles of every column of numbers. They need the values in memory, so many rows are thinned out.
fn quantiles(frame: &LazyFrame, schema: &Schema, rows: u64, columns: &mut [ColumnStats]) -> PolarsResult<()> {
    let every = usize::try_from(rows / EXACT).unwrap_or(1).max(1);
    let wanted: Vec<_> = schema
        .iter()
        .enumerate()
        .filter(|(_, (_, kind))| is_number(kind))
        .flat_map(|(place, (name, _))| {
            QUANTILES.map(|(what, share)| {
                let value = if every > 1 {
                    decimal(name).gather_every(every, 0)
                } else {
                    decimal(name)
                };

                value
                    .quantile(lit(share), QuantileMethod::Linear)
                    .alias(format!("{place}.{what}"))
            })
        })
        .collect();

    if wanted.is_empty() {
        return Ok(());
    }

    let found = Row(frame.clone().select(wanted).collect()?);

    for (place, column) in columns.iter_mut().enumerate() {
        let [q05, q25, median, q75, q95] = QUANTILES.map(|(what, _)| found.number(place, what));
        (column.q05, column.q25, column.median, column.q75, column.q95) = (q05, q25, median, q75, q95);
    }

    Ok(())
}

/// How many values lie outside the fences of Tukey.
fn outliers(frame: &LazyFrame, schema: &Schema, columns: &mut [ColumnStats]) -> PolarsResult<()> {
    let wanted: Vec<_> = schema
        .iter_names()
        .zip(columns.iter())
        .enumerate()
        .filter_map(|(place, (name, column))| {
            // A flag that is nearly always 0 has no spread, and its ones are no outliers.
            let (low, high) = (column.q25?, column.q75?);
            let reach = 1.5 * (high - low);
            let inside = decimal(name).is_between(lit(low - reach), lit(high + reach), ClosedInterval::Both);

            (low < high).then(|| inside.not().sum().alias(format!("{place}.outliers")))
        })
        .collect();

    if !wanted.is_empty() {
        let found = Row(frame
            .clone()
            .select(wanted)
            .collect_with_engine(Engine::Streaming)?
            .unwrap_single());

        for (place, column) in columns.iter_mut().enumerate() {
            column.outliers = found.number(place, "outliers");
        }
    }

    Ok(())
}

/// Equal-width bins for numbers and times, the most frequent values for anything else.
fn histograms(frame: &LazyFrame, schema: &Schema, found: &Row, columns: &mut [ColumnStats]) -> PolarsResult<()> {
    let mut plans = Vec::new();
    let mut places = Vec::new();

    for (place, (name, kind)) in schema.iter().enumerate() {
        if kind.is_nested() || *kind == DataType::Binary || *kind == DataType::Null {
            continue;
        }

        let column = col(name.clone());

        if !is_number(kind) && !kind.is_temporal() {
            let label = column.clone().cast(DataType::String).alias("label");
            let counts = frame
                .clone()
                .filter(column.is_not_null())
                .group_by([label])
                .agg([len().alias("count")]);
            let order = SortMultipleOptions::default().with_order_descending_multi([true, false]);
            plans.push(counts.sort(["count", "label"], order).limit(10));
            places.push((place, None));
            continue;
        }

        let physical = |what: &str| {
            let value = found.0.column(&format!("{place}.{what}")).ok()?;

            value
                .to_physical_repr()
                .cast(&DataType::Float64)
                .ok()?
                .get(0)
                .ok()?
                .extract::<f64>()
        };

        // What is infinite has no bins of equal width.
        if let (Some(low), Some(high)) = (physical("min"), physical("max"))
            && low < high
            && (high - low).is_finite()
        {
            let width = (high - low) / <f64 as From<i32>>::from(BINS);
            let bin = ((column.to_physical().cast(DataType::Float64) - lit(low)) / lit(width))
                .floor()
                .clip(lit(0), lit(BINS - 1))
                .cast(DataType::Int32);
            let counts = frame.clone().select([bin.alias("bin")]).drop_nulls(None);
            plans.push(counts.group_by([col("bin")]).agg([len().alias("count")]));
            places.push((place, Some((low, width, kind.clone()))));
        }
    }

    let counted: Vec<_> = plans.into_iter().map(|plan| plan.logical_plan).collect();
    let counted = LazyFrame::collect_all_with_engine(counted, Engine::Streaming, OptFlags::default())?;

    for (counts, (place, bins)) in counted.into_iter().zip(places) {
        let count: Vec<u64> = numbers_of(counts.column("count")?);
        columns[place].histogram = match bins {
            None => {
                let labels = counts.column("label")?.str()?;

                labels
                    .iter()
                    .zip(count)
                    .map(|(label, count)| Bin {
                        label: label.unwrap_or_default().to_owned(),
                        count,
                    })
                    .collect()
            }
            Some((low, width, kind)) => {
                let counts: HashMap<i32, u64> = numbers_of(counts.column("bin")?).into_iter().zip(count).collect();

                (0..BINS)
                    .map(|bin| {
                        let count = counts.get(&bin).copied().unwrap_or_default();

                        Ok(Bin {
                            label: start_of(low + <f64 as From<i32>>::from(bin) * width, &kind)?,
                            count,
                        })
                    })
                    .collect::<PolarsResult<_>>()?
            }
        };
    }

    Ok(())
}

fn numbers_of<T: NumCast + IsFloat + Default>(column: &Column) -> Vec<T> {
    column
        .as_materialized_series()
        .iter()
        .map(|value| value.extract().unwrap_or_default())
        .collect()
}

/// The start of a bin as people read it.
fn start_of(start: f64, kind: &DataType) -> PolarsResult<String> {
    if !kind.is_temporal() {
        return Ok(general(start, 4));
    }

    #[expect(
        clippy::cast_possible_truncation,
        reason = "it lies between two values of the column"
    )]
    let whole = Series::new(PlSmallStr::EMPTY, [start.round_ties_even() as i64]);
    let physical = if *kind == DataType::Date {
        whole.cast(&DataType::Int32)?
    } else {
        whole
    };

    Ok(physical.cast(kind)?.get(0)?.to_string())
}
