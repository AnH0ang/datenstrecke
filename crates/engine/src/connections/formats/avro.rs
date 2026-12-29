use polars::io::avro::{AvroReader, AvroWriter};
use polars::prelude::*;

use super::{Native, Options, content};
use crate::Refusal;
use crate::storage::Storage;

pub struct Avro;

impl Native for Avro {
    fn scan(&self, storage: &Storage, path: &str, _: &Options) -> Result<LazyFrame, Refusal> {
        Ok(AvroReader::new(content(storage, path)?).finish()?.lazy())
    }

    fn sink(&self, frame: LazyFrame, storage: &Storage, path: &str, _: &Options) -> Result<(), Refusal> {
        let mut written = Vec::new();
        AvroWriter::new(&mut written).finish(&mut frame.collect()?)?;

        storage.write(path, written)
    }
}
