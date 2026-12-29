use polars::prelude::*;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use super::fields::InputPort;
use super::{Kit, Step};
use crate::Refusal;
use crate::trace::Rows;

/// Appends the rows of other inputs.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct Concat {
    /// The inputs to append, by their ports.
    #[schemars(with = "Vec<InputPort>", length(min = 1))]
    with: Vec<String>,
    /// `diagonal` keeps columns that only one side has. `relaxed` finds a common type.
    #[serde(default)]
    how: How,
}

#[derive(Clone, Copy, Debug, Default, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "snake_case")]
enum How {
    #[default]
    Vertical,
    VerticalRelaxed,
    Diagonal,
    DiagonalRelaxed,
}

impl Step for Concat {
    fn reads(&self) -> Vec<&str> {
        self.with.iter().map(String::as_str).collect()
    }

    fn build(&self, rows: Rows, kit: &Kit<'_>) -> Result<Rows, Refusal> {
        let (name, diagonal, relaxed) = match self.how {
            How::Vertical => ("vertical", false, false),
            How::VerticalRelaxed => ("vertical_relaxed", false, true),
            How::Diagonal => ("diagonal", true, false),
            How::DiagonalRelaxed => ("diagonal_relaxed", true, true),
        };
        let mut frames = vec![rows.frame];

        for port in &self.with {
            frames.push(kit.input(port)?);
        }

        let options = UnionArgs {
            to_supertypes: relaxed,
            maintain_order: true,
            ..Default::default()
        };
        let frame = if diagonal {
            concat_lf_diagonal(frames, options)?
        } else {
            concat(frames, options)?
        };
        let others = self.with.join(", ");

        Ok(Rows::new(
            frame,
            format!("{}.pipe(lambda lf: pl.concat([lf, {others}], how='{name}'))", rows.code),
        ))
    }
}
