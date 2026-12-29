use polars::prelude::*;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use super::fields::{ColumnName, InputPort, NewColumn, OtherColumn};
use super::join::{columns, right};
use super::pairs::{Kept, OTHER, Pairs, ROW, best};
use super::pick::named;
use super::{Kit, Step};
use crate::Refusal;
use crate::trace::{Rows, text, texts};

/// Joins texts that are written alike, such as names with typing errors.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct JoinFuzzy {
    /// The input to join, by its port.
    #[schemars(with = "InputPort")]
    with: String,
    /// The text here.
    #[schemars(with = "ColumnName")]
    on: String,
    /// The text there.
    #[schemars(with = "OtherColumn")]
    to: String,
    /// Columns that must be equal on both sides.
    #[serde(default)]
    #[schemars(with = "Vec<ColumnName>")]
    by: Vec<String>,
    /// The least similarity of a match, from 0 to 1, which is the same text.
    #[serde(default = "half")]
    #[schemars(extend("exclusiveMinimum" = 0, "maximum" = 1))]
    threshold: f64,
    /// Only the most similar text, or all of them.
    #[serde(default)]
    keep: Keep,
    /// `left` also keeps rows without a match.
    #[serde(default)]
    how: Kept,
    /// The column that gets the similarity.
    #[serde(default = "similarity")]
    #[schemars(with = "NewColumn")]
    into: String,
    #[serde(default = "right")]
    suffix: String,
}

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "snake_case")]
enum Keep {
    #[default]
    Best,
    All,
}

const fn half() -> f64 {
    0.5
}

fn similarity() -> String {
    "similarity".to_owned()
}

const TEXT: &str = "__text";

impl Step for JoinFuzzy {
    fn reads(&self) -> Vec<&str> {
        vec![&self.with]
    }

    /// Texts are cut into pieces of three letters. Their similarity is the share of the pieces that both have.
    /// Capitals, accents and punctuation do not count.
    fn build(&self, rows: Rows, kit: &Kit<'_>) -> Result<Rows, Refusal> {
        let tables = Pairs::new(rows.frame, kit.input(&self.with)?);
        let (on, into, by) = (self.on.as_str(), self.into.as_str(), columns(&self.by));
        let keys: Vec<_> = std::iter::once(col(on)).chain(by.clone()).collect();
        // Texts that repeat are compared once.
        let texts_here = tables
            .rows
            .clone()
            .select(&keys)
            .unique_stable(None, UniqueKeepStrategy::First)
            .with_row_index(TEXT, None);
        let piece = |number: &str, column: &str| {
            std::iter::once(col(number))
                .chain(by.clone())
                .chain([col(column).alias("piece")])
                .collect::<Vec<_>>()
        };
        let here = pieces(texts_here.clone().select(piece(TEXT, on)), TEXT)?;
        let there = pieces(tables.others.clone().select(piece(OTHER, &self.to)), OTHER)?;
        let shared: Vec<_> = std::iter::once(col("piece")).chain(by.clone()).collect();
        let sizes = col("size").first() + col("size_other").first();
        let mut pairs = here
            .join_builder()
            .with(there)
            .on(shared)
            .suffix("_other")
            .finish()?
            .group_by([col(TEXT), col(OTHER)])
            .agg([(lit(2.0) * len()).true_div(sizes).alias(into)])
            .filter(col(into).gt_eq(lit(self.threshold)));

        if self.keep == Keep::Best {
            pairs = best(pairs, into, true, TEXT);
        }

        let found = tables
            .rows
            .clone()
            .join_builder()
            .with(texts_here)
            .on(keys)
            .join_nulls(true)
            .finish()?
            .join(pairs, [col(TEXT)], [col(TEXT)], JoinArgs::new(JoinType::Inner))?
            .select([col(ROW), col(OTHER), col(into)]);
        let code = format!(
            "{}.pipe(ds.join_fuzzy, {}, on={}, to={}, by={}, threshold={:?}, keep='{}', how='{}', into={}, suffix={})",
            rows.code,
            self.with,
            text(on),
            text(&self.to),
            texts(&self.by),
            self.threshold,
            if self.keep == Keep::Best { "best" } else { "all" },
            self.how.name(),
            text(into),
            text(&self.suffix)
        );

        Ok(Rows::new(tables.join(found, self.how, &self.suffix)?, code))
    }
}

/// One row per text and piece, with how many pieces the text has. Each word starts and ends with a blank.
fn pieces(texts: LazyFrame, number: &str) -> PolarsResult<LazyFrame> {
    let plain = col("piece")
        .str()
        .to_lowercase()
        .str()
        .normalize(UnicodeForm::NFKD)
        .str()
        .replace_all(lit(r"\p{M}"), lit(""), false);
    let words = plain
        .str()
        .replace_all(lit(r"[^\p{L}\p{N}]+"), lit(" "), false)
        .str()
        .strip_chars(lit(NULL))
        .str()
        .replace_all(lit(" "), lit("  "), true);
    let starts = int_ranges(
        lit(0),
        col("piece").str().len_chars().cast(DataType::Int64) - lit(2),
        lit(1),
        DataType::Int64,
    );

    let size = len().over([col(number)])?.alias("size");
    let pieces = texts
        .with_columns([concat_str([lit("  "), words, lit(" ")], "", false).alias("piece")])
        .with_columns([starts.alias("start")])
        .explode(
            named(&["start"], true),
            ExplodeOptions {
                empty_as_null: false,
                keep_nulls: true,
            },
        )
        .with_columns([col("piece").str().slice(col("start"), lit(3))])
        .filter(col("piece").str().ends_with(lit("  ")).not())
        .drop(named(&["start"], true))
        .unique(None, UniqueKeepStrategy::Any)
        .with_columns([size]);

    Ok(pieces)
}
