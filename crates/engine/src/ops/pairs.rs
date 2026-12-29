use polars::prelude::*;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use super::pick::named;

/// Which rows a join keeps that finds its pairs in another way than by equal keys. Left also keeps the ones
/// without a match.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "snake_case")]
pub enum Kept {
    #[default]
    Left,
    Inner,
}

impl Kept {
    pub const fn name(self) -> &'static str {
        match self {
            Self::Left => "left",
            Self::Inner => "inner",
        }
    }
}

pub const ROW: &str = "__row";
pub const OTHER: &str = "__other";

/// Two tables whose rows have numbers, so that pairs of them can be named.
pub struct Pairs {
    pub rows: LazyFrame,
    pub others: LazyFrame,
}

impl Pairs {
    /// The numbers have one name at first. Polars reads a file that is on both sides only once, and loses the second
    /// name.
    pub fn new(rows: LazyFrame, others: LazyFrame) -> Self {
        Self {
            rows: rows.with_row_index(ROW, None),
            others: others.with_row_index(ROW, None).rename([ROW], [OTHER], true),
        }
    }

    /// Puts the tables together by the pairs of numbers that belong to each other.
    pub fn join(self, pairs: LazyFrame, how: Kept, suffix: &str) -> PolarsResult<LazyFrame> {
        let kept = if how == Kept::Left {
            JoinType::Left
        } else {
            JoinType::Inner
        };

        let joined = self
            .rows
            .join_builder()
            .with(pairs.sort([ROW, OTHER], SortMultipleOptions::default()))
            .on([col(ROW)])
            .how(kept)
            .maintain_order(MaintainOrderJoin::LeftRight)
            .finish()?
            .join_builder()
            .with(self.others)
            .on([col(OTHER)])
            .how(JoinType::Left)
            .suffix(suffix)
            .maintain_order(MaintainOrderJoin::Left)
            .finish()?;

        Ok(joined.drop(named(&[ROW, OTHER], true)))
    }
}

/// The first pair of each key, after sorting. It is the best one.
pub fn best(pairs: LazyFrame, by: &str, descending: bool, key: &str) -> LazyFrame {
    pairs
        .sort(
            [by, OTHER],
            SortMultipleOptions::default().with_order_descending_multi([descending, false]),
        )
        .unique_stable(Some(named(&[key], true)), UniqueKeepStrategy::First)
}
