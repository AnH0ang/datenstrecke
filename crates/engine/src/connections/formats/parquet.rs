use polars::prelude::*;
use serde::Deserialize;

use super::{Native, Options, settings, sink_parquet};
use crate::Refusal;
use crate::storage::Storage;

pub struct Parquet;

#[derive(Default, Deserialize)]
#[serde(default, deny_unknown_fields)]
struct Reading {
    /// Whether folders such as `year=2026` are columns. Without it, they are when there are some.
    hive_partitioning: Option<bool>,
    missing_columns: Missing,
    include_file_paths: Option<String>,
}

#[derive(Default, Deserialize, PartialEq)]
#[serde(rename_all = "snake_case")]
enum Missing {
    #[default]
    Raise,
    Insert,
}

impl Native for Parquet {
    fn scan(&self, storage: &Storage, path: &str, options: &Options) -> Result<LazyFrame, Refusal> {
        let (reading, location): (Reading, _) = (settings(options)?, storage.location(path));

        Ok(LazyFrame::scan_parquet(
            location.path,
            ScanArgsParquet {
                cloud_options: location.options.map(|options| (*options).clone()),
                hive_options: HiveOptions {
                    enabled: reading.hive_partitioning,
                    ..Default::default()
                },
                allow_missing_columns: reading.missing_columns == Missing::Insert,
                include_file_paths: reading.include_file_paths.map(Into::into),
                ..Default::default()
            },
        )?)
    }

    fn sink(&self, frame: LazyFrame, storage: &Storage, path: &str, options: &Options) -> Result<(), Refusal> {
        settings::<Nothing>(options)?;

        sink_parquet(frame, storage.location(path))
    }
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Nothing {}
