use polars::prelude::*;
use serde::{Deserialize, Serialize};

use super::Found;
use crate::Refusal;

/// One page of rows.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(default)]
pub struct Rows {
    pub sort: String,
    pub descending: bool,
    pub offset: u32,
    pub rows: u32,
}

impl Default for Rows {
    fn default() -> Self {
        Self {
            sort: String::new(),
            descending: false,
            offset: 0,
            rows: 1_000,
        }
    }
}

#[derive(Serialize)]
struct Page {
    offset: u32,
    /// All rows that fit the filters.
    total: u64,
}

impl Rows {
    pub fn explore(&self, frame: LazyFrame) -> Result<Found, Refusal> {
        let total = frame.clone().select([len()]);
        let sorted = if self.sort.is_empty() {
            frame
        } else {
            // Equal values keep their order, so that no row shows up on two pages.
            let options = SortMultipleOptions::default()
                .with_order_descending(self.descending)
                .with_nulls_last(true)
                .with_maintain_order(true);

            frame.sort([self.sort.as_str()], options)
        };
        let page = sorted.slice((self.offset as usize, self.rows as usize));
        let plans = vec![page.logical_plan, total.logical_plan];
        let mut found = LazyFrame::collect_all_with_engine(plans, Engine::Streaming, OptFlags::default())?.into_iter();
        let (page, total) = (found.next().unwrap_or_default(), found.next().unwrap_or_default());
        let total = total
            .columns()
            .first()
            .and_then(|column| column.get(0).ok()?.extract())
            .unwrap_or_default();

        Ok(Found {
            rows: Some(page),
            ..Found::of(&Page {
                offset: self.offset,
                total,
            })?
        })
    }
}
