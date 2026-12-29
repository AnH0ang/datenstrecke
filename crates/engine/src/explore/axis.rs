//! The horizontal axis of a chart: which place on it a value belongs to.

use polars::lazy::dsl;
use polars::prelude::*;
use serde::{Deserialize, Serialize};
use serde_json::Value;

use super::finite;
use crate::Refusal;
use crate::learning::features::is_number;
use crate::numbers::grouped;

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Every {
    #[default]
    Auto,
    Hour,
    Day,
    Week,
    Month,
    Quarter,
    Year,
}

impl Every {
    const SPANS: [Self; 6] = [
        Self::Hour,
        Self::Day,
        Self::Week,
        Self::Month,
        Self::Quarter,
        Self::Year,
    ];

    pub const fn name(self) -> &'static str {
        match self {
            Self::Auto => "auto",
            Self::Hour => "hour",
            Self::Day => "day",
            Self::Week => "week",
            Self::Month => "month",
            Self::Quarter => "quarter",
            Self::Year => "year",
        }
    }

    /// How Polars writes the span, and about how many seconds it lasts.
    const fn span(self) -> (&'static str, f64) {
        match self {
            Self::Hour => ("1h", 3_600.0),
            Self::Auto | Self::Day => ("1d", 86_400.0),
            Self::Week => ("1w", 604_800.0),
            Self::Month => ("1mo", 2_629_800.0),
            Self::Quarter => ("1q", 7_889_400.0),
            Self::Year => ("1y", 31_557_600.0),
        }
    }
}

/// Places that a chart can have.
const MOST: f64 = 2_000.0;

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum Kind {
    Category,
    Number,
    Time,
}

pub struct Axis {
    pub kind: Kind,
    pub place: Expr,
    /// Every place in order, also one without rows. `None` for categories, which are ranked by what is measured.
    pub places: Option<Vec<Value>>,
    /// How wide a place is, for numbers that are put into bins.
    pub step: Option<f64>,
    pub every: &'static str,
}

/// The axis for a column. Where it is `spaced`, equal distances on it mean equal differences.
pub fn axis_of(frame: &LazyFrame, name: &str, bins: usize, every: Every, spaced: bool) -> Result<Axis, Refusal> {
    let kind = frame.clone().collect_schema()?.try_get(name)?.clone();

    match &kind {
        DataType::Date | DataType::Datetime(..) => time_axis(frame, name, &kind, every),
        kind if is_number(kind) => number_axis(frame, name, bins, spaced),
        _ => Ok(Axis {
            kind: Kind::Category,
            place: col(name).cast(DataType::String).fill_null(lit("null")),
            places: None,
            step: None,
            every: "",
        }),
    }
}

fn ends(frame: &LazyFrame, value: &Expr) -> PolarsResult<(Option<f64>, Option<f64>)> {
    let value = value.clone().to_physical().cast(DataType::Float64);
    let found = frame
        .clone()
        .select([value.clone().min().alias("low"), value.max().alias("high")])
        .collect()?;
    let end = |name: &str| Ok::<_, PolarsError>(found.column(name)?.get(0)?.extract::<f64>());

    Ok((end("low")?, end("high")?))
}

#[expect(
    clippy::cast_precision_loss,
    clippy::cast_possible_truncation,
    reason = "a chart has few places"
)]
fn number_axis(frame: &LazyFrame, name: &str, bins: usize, spaced: bool) -> Result<Axis, Refusal> {
    let values = finite(col(name));
    let single = frame
        .clone()
        .select([values.clone().alias("value")])
        .drop_nulls(None)
        .unique(None, UniqueKeepStrategy::Any)
        .limit(bins as IdxSize + 1)
        .sort(["value"], SortMultipleOptions::default())
        .collect()?;
    let single: Vec<f64> = single.column("value")?.f64()?.iter().flatten().collect();
    let axis = |place: Expr, places: Vec<f64>, step: Option<f64>| Axis {
        kind: Kind::Number,
        place,
        places: Some(places.into_iter().map(Value::from).collect()),
        step,
        every: "",
    };

    if single.len() <= 1 || (single.len() <= bins && !spaced) {
        return Ok(axis(values, single, None));
    }

    let (Some(low), Some(high)) = ends(frame, &values)? else {
        return Ok(axis(values, single, None));
    };

    if high - low < bins as f64 && single.len() <= bins && single.iter().all(|value| value.fract() == 0.0) {
        // Few whole numbers, such as the stars of a review, have a place each.
        return Ok(axis(
            values,
            (0..=(high - low) as i64).map(|index| low + index as f64).collect(),
            None,
        ));
    }

    let step = round_step((high - low) / bins as f64);
    let first = (low / step).floor();
    // The largest value belongs to the last bin, also when it lies on its end.
    let count = ((high / step).ceil() - first).max(1.0);
    // A start such as 0.30000000000000004 is written as 0.3.
    let starts = (0..count as i64)
        .map(|index| short((first + index as f64) * step))
        .collect::<Vec<_>>();
    let index = ((values / lit(step)).floor() - lit(first)).clip(lit(0.0), lit(count - 1.0));
    let place = lit(Series::new("starts".into(), &starts)).gather(index.cast(DataType::Int64), false);

    Ok(axis(place, starts, Some(step)))
}

/// The closest width of the form 1, 2 or 5 times a power of ten.
fn round_step(width: f64) -> f64 {
    let power = 10f64.powf(width.log10().floor());
    let far = |step: f64| (step / width).ln().abs();

    [1.0, 2.0, 5.0, 10.0]
        .map(|factor| factor * power)
        .into_iter()
        .min_by(|one, other| far(*one).total_cmp(&far(*other)))
        .unwrap_or(width)
}

/// With twelve digits that count.
fn short(number: f64) -> f64 {
    format!("{number:.11e}").parse().unwrap_or(number)
}

fn time_axis(frame: &LazyFrame, name: &str, kind: &DataType, every: Every) -> Result<Axis, Refusal> {
    let column = col(name);
    let (Some(low), Some(high)) = ends(frame, &column)? else {
        return Ok(Axis {
            kind: Kind::Time,
            place: column,
            places: Some(Vec::new()),
            step: None,
            every: "",
        });
    };
    let second = match kind {
        DataType::Datetime(TimeUnit::Nanoseconds, _) => 1e9,
        DataType::Datetime(TimeUnit::Microseconds, _) => 1e6,
        DataType::Datetime(TimeUnit::Milliseconds, _) => 1e3,
        _ => 1.0 / 86_400.0,
    };
    let seconds = (high - low) / second;
    let mut chosen = match every {
        Every::Auto => Every::SPANS
            .into_iter()
            .find(|span| seconds / span.span().1 <= 60.0)
            .unwrap_or(Every::Year),
        every => every,
    };

    if *kind == DataType::Date && chosen == Every::Hour {
        chosen = Every::Day;
    }

    let (span, length) = chosen.span();

    if seconds / length > MOST {
        let message = format!(
            "One place per {} is more than {}. Choose a longer time",
            chosen.name(),
            grouped(2_000)
        );

        return Err(Refusal::new(message));
    }

    let place = column.dt().truncate(lit(span));
    let (start, end) = (place.clone().min(), place.clone().max());
    let every_place = if *kind == DataType::Date {
        dsl::date_range(
            Some(start),
            Some(end),
            Some(Duration::parse(span)),
            None,
            ClosedWindow::Both,
        )
    } else {
        dsl::datetime_range(
            Some(start),
            Some(end),
            Some(Duration::parse(span)),
            None,
            ClosedWindow::Both,
            None,
            None,
        )
    }?;
    let found = frame.clone().select([every_place.alias("place")]).collect()?;
    let places = found
        .column("place")?
        .as_materialized_series()
        .iter()
        .map(|value| written(&value))
        .collect();

    Ok(Axis {
        kind: Kind::Time,
        place,
        places: Some(places),
        step: None,
        every: chosen.name(),
    })
}

/// A place as JSON holds it. A time has a `T` between the day and the hour.
pub fn written(place: &AnyValue<'_>) -> Value {
    match place {
        AnyValue::Null => Value::Null,
        AnyValue::Datetime(..) | AnyValue::DatetimeOwned(..) => place.to_string().replacen(' ', "T", 1).into(),
        value if value.get_str().is_some() => value.get_str().into(),
        value if value.is_primitive_numeric() => value.extract::<f64>().into(),
        value => value.to_string().into(),
    }
}
