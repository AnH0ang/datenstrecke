use std::num::NonZeroUsize;

use polars::prelude::*;
use serde::Deserialize;

use super::{Native, Options, content, settings};
use crate::Refusal;
use crate::storage::Storage;

/// One list of objects, which is read and written in one piece.
pub struct Json;

#[derive(Default, Deserialize)]
#[serde(default, deny_unknown_fields)]
struct Reading {
    infer_schema_length: Option<NonZeroUsize>,
}

impl Native for Json {
    fn scan(&self, storage: &Storage, path: &str, options: &Options) -> Result<LazyFrame, Refusal> {
        let reading: Reading = settings(options)?;

        Ok(JsonReader::new(content(storage, path)?)
            .infer_schema_len(reading.infer_schema_length.or(NonZeroUsize::new(100)))
            .finish()?
            .lazy())
    }

    fn sink(&self, frame: LazyFrame, storage: &Storage, path: &str, _: &Options) -> Result<(), Refusal> {
        let mut written = Vec::new();
        JsonWriter::new(&mut written)
            .with_json_format(JsonFormat::Json)
            .finish(&mut frame.collect()?)?;

        storage.write(path, written)
    }
}
