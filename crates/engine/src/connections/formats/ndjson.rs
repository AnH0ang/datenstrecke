use std::num::NonZeroUsize;

use polars::prelude::*;
use serde::Deserialize;

use super::{Native, Options, settings, stream};
use crate::Refusal;
use crate::storage::Storage;

pub struct Ndjson;

#[derive(Default, Deserialize)]
#[serde(default, deny_unknown_fields)]
struct Reading {
    infer_schema_length: Option<NonZeroUsize>,
    ignore_errors: bool,
    include_file_paths: Option<String>,
    n_rows: Option<usize>,
}

impl Native for Ndjson {
    fn scan(&self, storage: &Storage, path: &str, options: &Options) -> Result<LazyFrame, Refusal> {
        let (reading, location): (Reading, _) = (settings(options)?, storage.location(path));

        Ok(LazyJsonLineReader::new(location.path)
            .with_cloud_options(location.options.map(|options| (*options).clone()))
            .with_infer_schema_length(reading.infer_schema_length.or(NonZeroUsize::new(100)))
            .with_ignore_errors(reading.ignore_errors)
            .with_include_file_paths(reading.include_file_paths.map(Into::into))
            .with_n_rows(reading.n_rows)
            .finish()?)
    }

    fn sink(&self, frame: LazyFrame, storage: &Storage, path: &str, _: &Options) -> Result<(), Refusal> {
        stream(
            frame,
            storage.location(path),
            FileWriteFormat::NDJson(NDJsonWriterOptions::default()),
        )
    }
}
