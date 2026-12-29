use std::sync::LazyLock;

use polars::lazy::dsl;
use polars::prelude::*;
use regex::Regex;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};
use serde_json::Value;

use super::fields::{ColumnName, InputPort, OtherColumn};
use super::pairs::{Kept, OTHER, Pairs, ROW};
use super::{Kit, Step};
use crate::Refusal;
use crate::trace::{Rows, text, texts};

/// Joins each place to the areas that it lies in.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct JoinArea {
    /// The input with the areas, by its port.
    #[schemars(with = "InputPort")]
    with: String,
    /// The columns of latitude and longitude here.
    #[schemars(with = "[ColumnName; 2]")]
    at: [String; 2],
    /// The column there that holds polygons, as `GeoJSON` or WKT.
    #[schemars(with = "OtherColumn")]
    area: String,
    /// `left` also keeps rows without a match.
    #[serde(default)]
    how: Kept,
    #[serde(default = "super::join::right")]
    suffix: String,
}

impl Step for JoinArea {
    fn reads(&self) -> Vec<&str> {
        vec![&self.with]
    }

    fn build(&self, rows: Rows, kit: &Kit<'_>) -> Result<Rows, Refusal> {
        let tables = Pairs::new(rows.frame, kit.input(&self.with)?);
        let [north, east] = &self.at;
        let places = tables
            .rows
            .clone()
            .select([col(ROW), col(north.as_str()).alias("y"), col(east.as_str()).alias("x")])
            .drop_nulls(None);
        let edges = tables
            .others
            .clone()
            .select([col(OTHER), col(self.area.as_str()).alias("area")])
            .map(
                |areas| edges(&areas),
                AllowedOptimizations::default(),
                Some(Arc::new(|_: &Schema| Ok(Arc::new(edge_schema())))),
                Some("edges"),
            );
        let (low, high) = (
            dsl::min_horizontal([col("y1"), col("y2")])?,
            dsl::max_horizontal([col("y1"), col("y2")])?,
        );
        // A place is inside when a line from it to the east crosses the outlines an odd number of times.
        let crossing = col("x1") + (col("y") - col("y1")) / (col("y2") - col("y1")) * (col("x2") - col("x1"));
        let pairs = places
            .join_builder()
            .with(edges.with_columns([low.alias("low"), high.alias("high")]))
            .join_where(vec![col("y").gt_eq(col("low")), col("y").lt(col("high"))])
            .filter(col("x").lt(crossing))
            .group_by([col(ROW), col(OTHER)])
            .agg([len().alias("crossings")])
            .filter((col("crossings") % lit(2)).eq(lit(1)))
            .select([col(ROW), col(OTHER)]);
        let code = format!(
            "{}.pipe(ds.join_area, {}, at={}, area={}, how='{}', suffix={})",
            rows.code,
            self.with,
            texts(&self.at),
            text(&self.area),
            self.how.name(),
            text(&self.suffix)
        );

        Ok(Rows::new(tables.join(pairs, self.how, &self.suffix)?, code))
    }
}

fn edge_schema() -> Schema {
    let ends = ["x1", "y1", "x2", "y2"].map(|end| Field::new(end.into(), DataType::Float64));

    std::iter::once(Field::new(OTHER.into(), IDX_DTYPE))
        .chain(ends)
        .collect()
}

/// One row per edge of every area, holes included.
fn edges(areas: &DataFrame) -> PolarsResult<DataFrame> {
    let (numbers, texts) = (areas.column(OTHER)?.idx()?, areas.column("area")?.str()?);
    let mut found = Vec::new();

    for (number, area) in numbers.iter().zip(texts.iter()) {
        let (Some(number), Some(area)) = (number, area) else {
            continue;
        };
        let rings = rings(area).ok_or_else(|| {
            let start: String = area.chars().take(40).collect();
            polars_err!(ComputeError: "{start} is not a polygon as GeoJSON or WKT")
        })?;

        for ring in rings {
            found.extend(ring.windows(2).map(|ends| (number, ends[0], ends[1])));
        }
    }

    let column = |end: fn(&([f64; 2], [f64; 2])) -> f64| {
        found.iter().map(|(_, from, to)| end(&(*from, *to))).collect::<Vec<_>>()
    };

    DataFrame::new_infer_height(vec![
        IdxCa::from_vec(OTHER.into(), found.iter().map(|(number, ..)| *number).collect()).into_column(),
        Column::new("x1".into(), column(|(from, _)| from[0])),
        Column::new("y1".into(), column(|(from, _)| from[1])),
        Column::new("x2".into(), column(|(_, to)| to[0])),
        Column::new("y2".into(), column(|(_, to)| to[1])),
    ])
}

type Ring = Vec<[f64; 2]>;

fn rings(area: &str) -> Option<Vec<Ring>> {
    if area.trim_start().starts_with('{') {
        rings_of_json(&serde_json::from_str(area).ok()?)
    } else {
        rings_of_wkt(area)
    }
}

fn rings_of_json(shape: &Value) -> Option<Vec<Ring>> {
    let shape = shape
        .get("geometry")
        .filter(|geometry| !geometry.is_null())
        .unwrap_or(shape);
    let coordinates = shape.get("coordinates")?;

    match shape.get("type")?.as_str()? {
        "Polygon" => flat(serde_json::from_value(coordinates.clone()).ok()?),
        "MultiPolygon" => {
            let parts: Vec<Vec<Vec<Vec<f64>>>> = serde_json::from_value(coordinates.clone()).ok()?;

            Some(parts.into_iter().map(flat).collect::<Option<Vec<_>>>()?.concat())
        }
        _ => None,
    }
}

/// Longitude and latitude of every point. A height is left out.
fn flat(rings: Vec<Vec<Vec<f64>>>) -> Option<Vec<Ring>> {
    rings
        .into_iter()
        .map(|ring| {
            ring.into_iter()
                .map(|point| Some([*point.first()?, *point.get(1)?]))
                .collect()
        })
        .collect()
}

fn rings_of_wkt(area: &str) -> Option<Vec<Ring>> {
    static RING: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"\(([^()]+)\)").expect("the pattern is fixed"));

    if !area.to_uppercase().contains("POLYGON") {
        return None;
    }

    RING.captures_iter(area)
        .map(|ring| {
            ring[1]
                .split(',')
                .map(|point| {
                    let mut numbers = point.split_whitespace().map(str::parse);
                    Some([numbers.next()?.ok()?, numbers.next()?.ok()?])
                })
                .collect()
        })
        .collect()
}
