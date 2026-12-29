use polars::prelude::*;

use super::{Native, Options, source, stream};
use crate::Refusal;
use crate::storage::Storage;

pub struct Ipc;

impl Native for Ipc {
    fn scan(&self, storage: &Storage, path: &str, _: &Options) -> Result<LazyFrame, Refusal> {
        let (sources, settings) = source(storage.location(path));

        Ok(LazyFrame::scan_ipc_sources(
            sources,
            IpcScanOptions::default(),
            settings,
        )?)
    }

    fn sink(&self, frame: LazyFrame, storage: &Storage, path: &str, _: &Options) -> Result<(), Refusal> {
        stream(
            frame,
            storage.location(path),
            FileWriteFormat::Ipc(IpcWriterOptions::default()),
        )
    }
}
