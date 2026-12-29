use polars::prelude::*;
use polars_plan::dsl::DslBuilder;
use serde::Deserialize;

use super::{Native, Options, settings, source};
use crate::Refusal;
use crate::storage::Storage;

/// Every line of a text file is a row.
pub struct Lines;

#[derive(Default, Deserialize)]
#[serde(default, deny_unknown_fields)]
struct Reading {
    /// The name of the column.
    name: Option<String>,
}

impl Native for Lines {
    fn scan(&self, storage: &Storage, path: &str, options: &Options) -> Result<LazyFrame, Refusal> {
        let reading: Reading = settings(options)?;
        let (sources, settings) = source(storage.location(path));
        let name = reading.name.unwrap_or_else(|| "lines".to_owned());

        Ok(DslBuilder::scan_lines(sources, settings, name.into())?.build().into())
    }

    fn sink(&self, _: LazyFrame, _: &Storage, _: &str, _: &Options) -> Result<(), Refusal> {
        Err(Refusal::new("Lines can be read but not written").at("format"))
    }
}
