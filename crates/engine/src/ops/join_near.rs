use polars::prelude::*;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use super::distance::{Unit, between};
use super::fields::{ColumnName, InputPort, NewColumn, OtherColumn};
use super::pairs::{Kept, OTHER, Pairs, ROW, best};
use super::{Kit, Step};
use crate::Refusal;
use crate::trace::{Rows, text, texts};

/// Joins places that are close to each other.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct JoinNear {
    /// The input to join, by its port.
    #[schemars(with = "InputPort")]
    with: String,
    /// The columns of latitude and longitude here.
    #[schemars(with = "[ColumnName; 2]")]
    at: [String; 2],
    /// The columns of latitude and longitude there.
    #[schemars(with = "[OtherColumn; 2]")]
    to: [String; 2],
    /// The largest distance. Without it, every pair of rows is compared.
    #[schemars(extend("exclusiveMinimum" = 0))]
    within: Option<f64>,
    #[serde(default)]
    unit: Unit,
    /// Only the nearest place, or all of them.
    #[serde(default)]
    keep: Keep,
    /// `left` also keeps rows without a match.
    #[serde(default)]
    how: Kept,
    /// The column that gets the distance.
    #[serde(default = "distance")]
    #[schemars(with = "NewColumn")]
    into: String,
    #[serde(default = "super::join::right")]
    suffix: String,
}

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "snake_case")]
enum Keep {
    #[default]
    Nearest,
    All,
}

fn distance() -> String {
    "distance".to_owned()
}

/// The coordinates of a table under short names, without the rows that have none.
fn places(rows: &LazyFrame, number: &str, columns: &[String; 2], names: [&str; 2]) -> LazyFrame {
    let [north, east] = [0, 1].map(|index: usize| col(columns[index].as_str()).alias(names[index]));

    rows.clone().select([col(number), north, east]).drop_nulls(None)
}

impl Step for JoinNear {
    fn reads(&self) -> Vec<&str> {
        vec![&self.with]
    }

    fn build(&self, rows: Rows, kit: &Kit<'_>) -> Result<Rows, Refusal> {
        let tables = Pairs::new(rows.frame, kit.input(&self.with)?);
        let here = places(&tables.rows, ROW, &self.at, ["__y", "__x"]);
        let there = places(&tables.others, OTHER, &self.to, ["__v", "__u"]);
        let mut pairs = match self.within {
            None => here.cross_join(there, None),
            Some(within) => {
                // What is farther away to the north or south alone is left out before any distance is computed.
                let band = (within / self.unit.radius()).to_degrees() * 1.001;

                here.join_builder().with(there).join_where(vec![
                    col("__v").gt_eq(col("__y") - lit(band)),
                    col("__v").lt_eq(col("__y") + lit(band)),
                ])
            }
        };

        let into = self.into.as_str();
        pairs = pairs.select([
            col(ROW),
            col(OTHER),
            between(col("__y"), col("__x"), col("__v"), col("__u"), self.unit).alias(into),
        ]);

        if let Some(within) = self.within {
            pairs = pairs.filter(col(into).lt_eq(lit(within)));
        }

        if self.keep == Keep::Nearest {
            pairs = best(pairs, into, false, ROW);
        }

        let within = self
            .within
            .map_or_else(|| "None".to_owned(), |within| format!("{within:?}"));
        let code = format!(
            "{}.pipe(ds.join_near, {}, at={}, to={}, within={within}, unit='{}', keep='{}', how='{}', into={}, suffix={})",
            rows.code,
            self.with,
            texts(&self.at),
            texts(&self.to),
            self.unit.name(),
            if self.keep == Keep::Nearest { "nearest" } else { "all" },
            self.how.name(),
            text(into),
            text(&self.suffix),
        );

        Ok(Rows::new(tables.join(pairs, self.how, &self.suffix)?, code))
    }
}
