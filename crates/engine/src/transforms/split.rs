use blake2::digest::consts::U8;
use blake2::{Blake2b, Digest};
use indexmap::IndexMap;
use polars::prelude::*;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use super::ports::{DATA, Port, Signature};
use super::{Frames, Known, Reads, Trial, Wiring, Work};
use crate::Refusal;
use crate::flow::Holds;
use crate::numbers::general;
use crate::ops::fields::ByName;
use crate::ops::kit::named;
use crate::python::Functions;

/// Divides rows into named parts. Every part is an output port.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
pub struct Split {
    /// Part, which is an output port, to fraction.
    #[schemars(with = "ByName<f64>", extend("minProperties" = 2))]
    into: IndexMap<String, f64>,
    /// Rows with the same key land in the same part on every build.
    #[serde(default)]
    by: Vec<String>,
    /// A column with the time. The first part gets the oldest rows.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    order: Option<String>,
    /// Changes the assignment.
    #[serde(default)]
    seed: i64,
}

const PLACE: &str = "__place";
const ROW: &str = "__row";

impl Split {
    fn frames(&self, inputs: &Frames) -> Result<Frames, Refusal> {
        let mut frame = inputs
            .get(DATA)
            .cloned()
            .ok_or_else(|| Refusal::new("The input data is missing").at("inputs"))?;
        let mut keys = self.by.clone();

        if keys.is_empty() {
            frame = frame.with_row_index(ROW, None);
            keys.push(ROW.to_owned());
        }

        let place = if let Some(order) = &self.order {
            // Rows of the same moment have the same place, so they stay together...
            let rank = col(order.as_str()).rank(
                RankOptions {
                    method: RankMethod::Min,
                    descending: false,
                },
                None,
            );

            (rank.cast(DataType::Float64) - lit(1.0))
                .true_div(len())
                .fill_null(lit(0.0))
        } else {
            // The keys are named here, so that a missing column fails before the hash runs.
            let key = as_struct(
                keys.iter()
                    .map(|name| col(name.as_str()).cast(DataType::String))
                    .collect(),
            );
            let seed = self.seed;

            key.map(
                move |keys| places(seed, &keys),
                |_, field| Ok(Field::new(field.name().clone(), DataType::Float64)),
            )
        };
        let placed = frame.with_columns([place.alias(PLACE)]);
        let (mut parts, mut start) = (Frames::new(), 0.0);

        for (index, (name, fraction)) in self.into.iter().enumerate() {
            let end = if index + 1 == self.into.len() {
                1.0
            } else {
                start + fraction
            };
            let inside = col(PLACE).gt_eq(lit(start)).and(col(PLACE).lt(lit(end)));
            parts.insert(
                name.clone(),
                placed.clone().filter(inside).drop(named(&[PLACE, ROW], false)),
            );
            start = end;
        }

        Ok(parts)
    }
}

/// A number from 0 to 1 per row. Polars promises no stable hash between versions, so this one is fixed.
fn places(seed: i64, keys: &Column) -> PolarsResult<Column> {
    let fields = keys.struct_()?.fields_as_series();
    let texts = fields
        .iter()
        .map(|field| field.str())
        .collect::<PolarsResult<Vec<_>>>()?;
    let found = (0..keys.len()).map(|row| {
        let mut hash = Blake2b::<U8>::new();
        hash.update(format!("{seed}|"));

        for (index, text) in texts.iter().enumerate() {
            hash.update(if index > 0 { "\u{1f}" } else { "" });
            hash.update(text.get(row).unwrap_or("\0"));
        }

        #[expect(clippy::cast_precision_loss, reason = "Python rounds the same way")]
        let place = u64::from_be_bytes(hash.finalize().into()) as f64 / 2f64.powi(64);
        place
    });

    Ok(Float64Chunked::from_iter_values(keys.name().clone(), found).into_column())
}

impl Work for Split {
    fn signature(&self, _: &Wiring, _: &Functions) -> Signature {
        Signature::takes(&[(DATA, Port::TABLE)]).gives(self.into.keys().map(|part| (part.clone(), Holds::Table)))
    }

    fn problems(&self, _: &Wiring) -> Vec<Refusal> {
        let total: f64 = self.into.values().sum();
        let mut found = Vec::new();

        if (total - 1.0).abs() >= 1e-9 {
            found.push(Refusal::new(format!("The fractions sum to {}, not to 1", general(total, 6))).at("into"));
        }

        if !self.by.is_empty() && self.order.is_some() {
            found.push(Refusal::new("Give one of `by` or `order`").at("order"));
        }

        found
    }

    fn blamed(&self) -> &'static str {
        "by"
    }

    fn compile(&self, _: &Wiring, reads: &Reads<'_>) -> Result<Frames, Refusal> {
        self.frames(&reads.frames)
    }

    fn check(&self, _: &Wiring, trial: &mut Trial<'_>) -> Result<IndexMap<String, Known>, Refusal> {
        Ok(self
            .frames(&trial.frames)?
            .into_iter()
            .map(|(port, frame)| (port, Known::Table(frame)))
            .collect())
    }
}
