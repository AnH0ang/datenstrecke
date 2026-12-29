use polars::prelude::*;
use serde::{Deserialize, Serialize};
use serde_json::Value;

use super::axis::{Axis, Kind as AxisKind, axis_of, written};
use super::{Every, Found, finite, numbers_only};
use crate::Refusal;
use crate::learning::features::is_number;
use crate::names::column_missing;

/// Points that a scatter chart draws.
const POINTS: u64 = 2_000;
const COLORS: usize = 5;
const OTHER: &str = "Other";

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Kind {
    Bar,
    Line,
    Histogram,
    Scatter,
    Box,
}

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Measure {
    #[default]
    Count,
    Sum,
    Mean,
    Median,
    Min,
    Max,
    Distinct,
}

impl Measure {
    const fn name(self) -> &'static str {
        match self {
            Self::Count => "count",
            Self::Sum => "sum",
            Self::Mean => "mean",
            Self::Median => "median",
            Self::Min => "min",
            Self::Max => "max",
            Self::Distinct => "distinct",
        }
    }
}

/// The numbers behind one chart.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct Chart {
    pub kind: Kind,
    pub x: String,
    #[serde(default)]
    pub y: String,
    #[serde(default)]
    pub measure: Measure,
    #[serde(default)]
    pub color: String,
    #[serde(default)]
    pub every: Every,
    #[serde(default = "twenty")]
    pub bins: usize,
    /// Categories on the axis: the ones with the highest values.
    #[serde(default = "twenty")]
    pub limit: usize,
}

const fn twenty() -> usize {
    20
}

#[derive(Default, Serialize)]
struct Point {
    x: Value,
    y: Option<f64>,
    series: String,
    low: Option<f64>,
    q25: Option<f64>,
    q75: Option<f64>,
    high: Option<f64>,
}

#[derive(Serialize)]
struct Answer {
    axis: AxisKind,
    /// Every place on the axis, in order. Empty for a scatter chart.
    places: Vec<Value>,
    /// How wide a place is, where numbers were put into bins.
    step: Option<f64>,
    every: &'static str,
    series: Vec<String>,
    points: Vec<Point>,
    /// Rows that the chart is made of.
    rows: u64,
    /// For a scatter chart: how many of them it shows.
    drawn: Option<usize>,
    /// Categories that did not fit on the axis.
    left_out: usize,
}

impl Chart {
    pub fn explore(&self, mut frame: LazyFrame) -> Result<Found, Refusal> {
        let schema = frame.collect_schema()?;
        let columns: Vec<_> = schema.iter_names().map(polars::prelude::PlSmallStr::as_str).collect();

        if let Some(name) = [&self.x, &self.y, &self.color]
            .into_iter()
            .find(|name| !name.is_empty() && !schema.contains(name.as_str()))
        {
            return Err(Refusal::new(column_missing(name, &columns)));
        }

        let kind = schema.try_get(&self.x)?;

        if is_number(kind) || kind.is_temporal() {
            frame = frame.filter(col(self.x.as_str()).is_not_null());
        }

        let answer = match self.kind {
            Kind::Scatter => self.scatter(&frame, &schema)?,
            Kind::Box => self.boxes(frame, &schema)?,
            _ => self.measured(&frame, &schema)?,
        };

        Found::of(&answer)
    }

    /// One value per place, and per color.
    fn measured(&self, frame: &LazyFrame, schema: &Schema) -> Result<Answer, Refusal> {
        let value = self.value(schema)?;
        let axis = axis_of(frame, &self.x, self.bins, self.every, self.kind != Kind::Bar)?;
        let (color, series) = self.colors(frame)?;
        let measured = if self.y.is_empty() { &self.x } else { &self.y };
        let mut data = frame.clone().select([
            axis.place.clone().alias("x"),
            col(measured.as_str()).alias("value"),
            color.alias("series"),
        ]);
        let (mut places, mut left_out) = (axis.places.clone(), 0);

        if places.is_none() {
            let order = SortMultipleOptions::default().with_order_descending_multi([true, false]);
            let ranked = data
                .clone()
                .group_by([col("x")])
                .agg([value.clone().alias("y")])
                .sort(["y", "x"], order);
            let ranked = ranked.collect()?;
            let names: Vec<_> = ranked
                .column("x")?
                .str()?
                .iter()
                .flatten()
                .take(self.limit)
                .map(str::to_owned)
                .collect();
            left_out = ranked.height().saturating_sub(self.limit);
            data = data.filter(col("x").is_in(lit(Series::new("places".into(), &names)).implode(true), false));
            places = Some(names.into_iter().map(Value::from).collect());
        }

        let found = data
            .group_by([col("x"), col("series")])
            .agg([finite(value).alias("y")])
            .collect()?;

        Self::answer(axis, places.unwrap_or_default(), &found, series, frame, left_out)
    }

    /// What is measured, from the column `value`.
    fn value(&self, schema: &Schema) -> Result<Expr, Refusal> {
        if self.kind == Kind::Histogram || self.measure == Measure::Count {
            return Ok(len());
        }

        if self.y.is_empty() {
            return Err(Refusal::new(format!(
                "Choose the column to take the {} of",
                self.measure.name()
            )));
        }

        if self.measure == Measure::Distinct {
            return Ok(col("value").n_unique());
        }

        numbers_only(schema, &self.y, &format!("The {}", self.measure.name()))?;
        let number = col("value").cast(DataType::Float64).fill_nan(lit(NULL));

        Ok(match self.measure {
            Measure::Sum => number.sum(),
            Measure::Mean => number.mean(),
            Measure::Median => number.median(),
            Measure::Min => number.min(),
            _ => number.max(),
        })
    }

    /// The series of a row, and all of them. The most frequent have a color each, and the others share one.
    fn colors(&self, frame: &LazyFrame) -> Result<(Expr, Vec<String>), Refusal> {
        if self.color.is_empty() {
            return Ok((lit(""), vec![String::new()]));
        }

        let value = col(self.color.as_str()).cast(DataType::String).fill_null(lit("null"));
        let order = SortMultipleOptions::default().with_order_descending_multi([true, false]);
        let ranked = frame
            .clone()
            .group_by([value.clone().alias("name")])
            .agg([len().alias("n")])
            .sort(["n", "name"], order)
            .limit(6)
            .collect()?;
        let mut names: Vec<_> = ranked
            .column("name")?
            .str()?
            .iter()
            .flatten()
            .map(str::to_owned)
            .collect();

        if names.len() <= COLORS {
            names.sort_unstable();

            return Ok((value, names));
        }

        names.truncate(COLORS - 1);
        names.sort_unstable();
        let kept = lit(Series::new("kept".into(), &names)).implode(true);
        let series = when(value.clone().is_in(kept, false)).then(value).otherwise(lit(OTHER));
        names.push(OTHER.to_owned());

        Ok((series, names))
    }

    /// The middle half of the values at each place, and how far the others reach without the outliers.
    fn boxes(&self, frame: LazyFrame, schema: &Schema) -> Result<Answer, Refusal> {
        if self.y.is_empty() {
            return Err(Refusal::new("Choose the column whose spread is shown"));
        }

        numbers_only(schema, &self.y, "A box plot")?;
        let frame = frame.filter(col(self.y.as_str()).is_not_null());
        let axis = axis_of(&frame, &self.x, self.bins, self.every, false)?;
        let y = || col("value");
        let quarter = |share: f64| y().quantile(lit(share), QuantileMethod::Linear);
        let reach = || lit(1.5) * (quarter(0.75) - quarter(0.25));
        let order = SortMultipleOptions::default().with_order_descending_multi([true, false]);
        let mut found = frame
            .clone()
            .select([
                axis.place.clone().alias("x"),
                col(self.y.as_str()).cast(DataType::Float64).alias("value"),
            ])
            .filter(y().is_finite())
            .group_by([col("x")])
            .agg([
                len().alias("n"),
                y().median().alias("y"),
                y().filter(y().gt_eq(quarter(0.25) - reach())).min().alias("low"),
                quarter(0.25).alias("q25"),
                quarter(0.75).alias("q75"),
                y().filter(y().lt_eq(quarter(0.75) + reach())).max().alias("high"),
            ])
            .sort(["n", "x"], order)
            .collect()?;
        let (mut places, mut left_out) = (axis.places.clone(), 0);

        if places.is_none() {
            left_out = found.height().saturating_sub(self.limit);
            found = found.head(Some(self.limit));
            places = Some(
                found
                    .column("x")?
                    .as_materialized_series()
                    .iter()
                    .map(|place| written(&place))
                    .collect(),
            );
        }

        Self::answer(
            axis,
            places.unwrap_or_default(),
            &found,
            vec![String::new()],
            &frame,
            left_out,
        )
    }

    /// Single rows. Of many, every tenth or hundredth is drawn.
    fn scatter(&self, frame: &LazyFrame, schema: &Schema) -> Result<Answer, Refusal> {
        if self.y.is_empty() {
            return Err(Refusal::new("Choose a column for each axis"));
        }

        let timed = matches!(schema.try_get(&self.x)?, DataType::Date | DataType::Datetime(..));

        if !timed {
            numbers_only(schema, &self.x, "A scatter chart")?;
        }

        numbers_only(schema, &self.y, "A scatter chart")?;
        let known = frame.clone().filter(
            col(self.x.as_str())
                .is_not_null()
                .and(col(self.y.as_str()).is_not_null()),
        );
        let (color, series) = self.colors(&known)?;
        let x = if timed {
            col(self.x.as_str())
        } else {
            finite(col(self.x.as_str()))
        };
        let wanted = frame
            .clone()
            .select([
                x.alias("x"),
                finite(col(self.y.as_str())).alias("y"),
                color.alias("series"),
            ])
            .filter(col("x").is_not_null().and(col("y").is_not_null()));
        let rows = count(&wanted)?;
        let every = usize::try_from(rows.div_ceil(POINTS).max(1)).unwrap_or(1);
        let found = wanted.select([all().as_expr().gather_every(every, 0)]).collect()?;

        Ok(Answer {
            axis: if timed { AxisKind::Time } else { AxisKind::Number },
            places: Vec::new(),
            step: None,
            every: "",
            series,
            points: points(&found)?,
            rows,
            drawn: Some(found.height()),
            left_out: 0,
        })
    }

    fn answer(
        axis: Axis,
        places: Vec<Value>,
        found: &DataFrame,
        series: Vec<String>,
        frame: &LazyFrame,
        left_out: usize,
    ) -> Result<Answer, Refusal> {
        Ok(Answer {
            axis: axis.kind,
            places,
            step: axis.step,
            every: axis.every,
            series,
            points: points(found)?,
            rows: count(frame)?,
            drawn: None,
            left_out,
        })
    }
}

fn count(frame: &LazyFrame) -> PolarsResult<u64> {
    Ok(frame
        .clone()
        .select([len()])
        .collect()?
        .column("len")?
        .get(0)?
        .extract()
        .unwrap_or_default())
}

fn points(found: &DataFrame) -> PolarsResult<Vec<Point>> {
    let number = |name: &str, row: usize| found.column(name).ok()?.get(row).ok()?.extract::<f64>();
    let text = |name: &str, row: usize| Some(found.column(name).ok()?.get(row).ok()?.get_str()?.to_owned());

    (0..found.height())
        .map(|row| {
            Ok(Point {
                x: written(&found.column("x")?.get(row)?),
                y: number("y", row),
                series: text("series", row).unwrap_or_default(),
                low: number("low", row),
                q25: number("q25", row),
                q75: number("q75", row),
                high: number("high", row),
            })
        })
        .collect()
}
