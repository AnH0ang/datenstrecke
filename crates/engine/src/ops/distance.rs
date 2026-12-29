use polars::prelude::*;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use super::fields::{ColumnName, NewColumn};
use super::{Kit, Step};
use crate::Refusal;
use crate::trace::{Rows, Term};

/// Measures the distance of two places in a straight line.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct Distance {
    /// Latitude and longitude: two columns, or two numbers.
    from: [Coordinate; 2],
    /// Latitude and longitude of the other place.
    to: [Coordinate; 2],
    #[serde(default)]
    unit: Unit,
    /// The column that gets the distance.
    #[serde(default = "column")]
    #[schemars(with = "NewColumn")]
    into: String,
}

#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
#[serde(untagged)]
enum Coordinate {
    Fixed(f64),
    Column(#[schemars(with = "ColumnName")] String),
}

#[derive(Clone, Copy, Debug, Default, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "snake_case")]
pub enum Unit {
    #[default]
    Km,
    M,
    Mi,
}

impl Unit {
    /// The mean radius of the earth.
    pub const fn radius(self) -> f64 {
        match self {
            Self::Km => 6371.0088,
            Self::M => 6_371_008.8,
            Self::Mi => 3958.7613,
        }
    }

    pub const fn name(self) -> &'static str {
        match self {
            Self::Km => "km",
            Self::M => "m",
            Self::Mi => "mi",
        }
    }
}

fn column() -> String {
    "distance".to_owned()
}

impl Coordinate {
    fn term(&self) -> Term {
        match self {
            Self::Fixed(number) => Term::new(lit(*number), format!("{number:?}")),
            Self::Column(name) => Term::column(name),
        }
    }
}

impl Step for Distance {
    fn build(&self, rows: Rows, _: &Kit<'_>) -> Result<Rows, Refusal> {
        let ends = self
            .from
            .iter()
            .chain(&self.to)
            .map(Coordinate::term)
            .collect::<Vec<_>>();
        let code = ends.iter().map(|end| end.code.as_str()).collect::<Vec<_>>().join(", ");
        let [north, east, to_north, to_east] = [0, 1, 2, 3].map(|index: usize| ends[index].expr.clone());
        let term = Term::new(
            between(north, east, to_north, to_east, self.unit),
            format!("ds.distance({code}, unit='{}')", self.unit.name()),
        );

        Ok(rows.with_columns(&[term.alias(&self.into)]))
    }
}

/// The distance over the ground, from coordinates in degrees.
pub fn between(north: Expr, east: Expr, to_north: Expr, to_east: Expr, unit: Unit) -> Expr {
    let [north, east, to_north, to_east] = [north, east, to_north, to_east].map(Expr::radians);
    let half = |angle: Expr| (angle / lit(2)).sin().pow(lit(2));
    let across = half(to_north.clone() - north.clone());
    let along = north.cos() * to_north.cos() * half(to_east - east);

    lit(2) * lit(unit.radius()) * (across + along).clip(lit(0), lit(1)).sqrt().arcsin()
}
