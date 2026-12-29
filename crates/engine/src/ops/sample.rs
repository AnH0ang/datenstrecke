use polars::prelude::*;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use super::fields::ColumnName;
use super::outliers::over;
use super::{Kit, Step};
use crate::Refusal;
use crate::random::Random;
use crate::trace::{Rows, Term, texts};

/// Keeps some rows, chosen at random. Every build chooses the same ones.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct Sample {
    /// How many rows to keep, of each group if there are some.
    #[schemars(range(min = 1))]
    rows: Option<u32>,
    /// In the place of rows: the share to keep, such as 0.1.
    #[schemars(extend("exclusiveMinimum" = 0, "maximum" = 1))]
    fraction: Option<f64>,
    /// Takes the sample from each group of these columns.
    #[serde(default)]
    #[schemars(with = "Vec<ColumnName>")]
    by: Vec<String>,
    /// Another number gives another sample.
    #[serde(default)]
    seed: i64,
}

impl Step for Sample {
    fn build(&self, rows: Rows, _: &Kit<'_>) -> Result<Rows, Refusal> {
        let (size, shown) = match (self.rows, self.fraction) {
            (Some(rows), None) => (lit(rows), format!("rows={rows}")),
            (None, Some(fraction)) => (
                (len() * lit(fraction)).round(0, RoundMode::HalfToEven),
                format!("fraction={fraction:?}"),
            ),
            _ => return Err(Refusal::new("Give either rows or fraction")),
        };
        let seed = self.seed;
        // One number follows from the one before, so the rows must not be divided, as `map` allows.
        let drawn = col("__row").apply_with_fmt_str(
            move |index| {
                let mut random = Random::new(seed);

                Ok(Column::new(
                    index.name().clone(),
                    (0..index.len()).map(|_| random.next()).collect::<Vec<_>>(),
                ))
            },
            |_, field| Ok(Field::new(field.name().clone(), DataType::Float64)),
            "draw",
        );
        let ordinal = RankOptions {
            method: RankMethod::Ordinal,
            descending: false,
        };
        let inside = over(Term::new(col("__draw").rank(ordinal, None).lt_eq(size), ""), &self.by)?;
        let frame = rows
            .frame
            .with_row_index("__row", None)
            .with_columns([drawn.alias("__draw")])
            .filter(inside.expr)
            .drop(super::pick::named(&["__row", "__draw"], true));

        Ok(Rows::new(
            frame,
            format!(
                "{}.pipe(ds.sample, {shown}, by={}, seed={seed})",
                rows.code,
                texts(&self.by)
            ),
        ))
    }
}
