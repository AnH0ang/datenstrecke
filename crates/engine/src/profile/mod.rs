//! What the columns of a preview hold: their statistics, and the steps that fit them.

mod suggestions;

use polars::prelude::*;
use serde::{Deserialize, Serialize};

pub use suggestions::Suggestion;

use crate::Refusal;
use crate::preview::{PreviewRequest, planned};
use crate::store::{ColumnStats, statistics};
use crate::workspace::Workspace;

#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct ColumnProfile {
    #[serde(flatten)]
    pub stats: ColumnStats,
    pub suggestions: Vec<Suggestion>,
}

#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct Profile {
    /// How many rows were looked at.
    pub rows: usize,
    pub columns: Vec<ColumnProfile>,
}

/// The columns of every row that a preview can reach, not only of the rows that it shows.
pub fn read(workspace: &Workspace, request: &PreviewRequest) -> Result<Profile, Refusal> {
    let (frame, _) = planned(workspace, request)?;

    of(&frame.limit(request.limit).collect()?)
}

pub fn of(frame: &DataFrame) -> Result<Profile, Refusal> {
    let columns = statistics(&frame.clone().lazy(), frame.height() as u64)?
        .into_iter()
        .map(|stats| {
            let values = frame.column(&stats.name)?.as_materialized_series();

            Ok(ColumnProfile {
                suggestions: suggestions::of(values, &stats)?,
                stats,
            })
        })
        .collect::<PolarsResult<_>>()?;

    Ok(Profile {
        rows: frame.height(),
        columns,
    })
}
