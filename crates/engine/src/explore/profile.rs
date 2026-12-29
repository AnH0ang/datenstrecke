use polars::prelude::*;
use serde::{Deserialize, Serialize};

use super::Found;
use crate::Refusal;
use crate::connections::sink_parquet;
use crate::storage::Storage;
use crate::store::{ColumnStats, statistics};

/// The statistics that a build records, for a dataset without a snapshot and for a snapshot from before them.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq, Serialize, Deserialize)]
pub struct Profile {}

#[derive(Serialize)]
struct Answer {
    rows: u64,
    columns: Vec<ColumnStats>,
}

impl Profile {
    pub fn explore(&self, frame: LazyFrame) -> Result<Found, Refusal> {
        // The statistics scan the rows several times, so they are read from their source once.
        let folder = tempfile::tempdir().map_err(|error| Refusal::new(error.to_string()).with_code("storage"))?;
        let location = Storage::disk(folder.path()).location("rows.parquet");
        sink_parquet(frame, location.clone())?;
        let kept = LazyFrame::scan_parquet(
            location.path,
            ScanArgsParquet {
                glob: false,
                ..Default::default()
            },
        )?;
        let rows = kept
            .clone()
            .select([len()])
            .collect()?
            .column("len")?
            .get(0)?
            .extract()
            .unwrap_or_default();

        Found::of(&Answer {
            rows,
            columns: statistics(&kept, rows)?,
        })
    }
}
