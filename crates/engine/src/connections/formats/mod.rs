//! The file formats: how each of them is read and written.

mod avro;
mod csv;
mod ipc;
mod json;
mod lines;
mod ndjson;
mod parquet;
pub mod spreadsheet;

use std::io::Cursor;

use bytes::Bytes;
use polars::prelude::*;
use serde::de::DeserializeOwned;
use serde_json::{Map, Value};

use crate::Refusal;
use crate::flow::place::Format as Name;
use crate::storage::{Location, Storage};

type Options = Map<String, Value>;

/// A format that is read and written here.
pub trait Native: Sync {
    fn scan(&self, storage: &Storage, path: &str, options: &Options) -> Result<LazyFrame, Refusal>;

    fn sink(&self, frame: LazyFrame, storage: &Storage, path: &str, options: &Options) -> Result<(), Refusal>;
}

pub enum Format {
    Native(&'static dyn Native),
    /// Tables of files, which only libraries for Python understand completely.
    Remote,
}

impl Format {
    /// The named format, or the one that the file extension stands for.
    pub fn of(path: &str, name: Option<Name>) -> Result<Self, Refusal> {
        let extension = path
            .rsplit_once('.')
            .map(|(_, extension)| extension.to_lowercase())
            .unwrap_or_default();
        let name = name.or(match extension.as_str() {
            "parquet" | "pq" => Some(Name::Parquet),
            "csv" | "tsv" => Some(Name::Csv),
            "ndjson" | "jsonl" => Some(Name::Ndjson),
            "arrow" | "ipc" | "feather" => Some(Name::Ipc),
            "lance" => Some(Name::Lance),
            "txt" | "log" => Some(Name::Lines),
            "json" => Some(Name::Json),
            "xlsx" | "xls" => Some(Name::Excel),
            "ods" => Some(Name::Ods),
            "avro" => Some(Name::Avro),
            _ => None,
        });

        Ok(match name {
            Some(Name::Parquet) => Self::Native(&parquet::Parquet),
            Some(Name::Csv) => Self::Native(&csv::Csv),
            Some(Name::Ndjson) => Self::Native(&ndjson::Ndjson),
            Some(Name::Ipc) => Self::Native(&ipc::Ipc),
            Some(Name::Lines) => Self::Native(&lines::Lines),
            Some(Name::Json) => Self::Native(&json::Json),
            Some(Name::Excel | Name::Ods) => Self::Native(&spreadsheet::Spreadsheet),
            Some(Name::Avro) => Self::Native(&avro::Avro),
            Some(Name::Delta | Name::Iceberg | Name::Lance) => Self::Remote,
            None => {
                return Err(Refusal::new(format!("Cannot tell the format of {path}. Set `format`")).at("format"));
            }
        })
    }
}

/// Settings from the file as the ones of a format.
fn settings<T: DeserializeOwned>(options: &Options) -> Result<T, Refusal> {
    serde_path_to_error::deserialize(Value::Object(options.clone())).map_err(|error| {
        let message = error.inner().to_string().replace('`', "");

        Refusal::new(message).at(error.path().to_string()).with_code("options")
    })
}

/// A setting that is a single character, such as a separator.
fn character(name: &str, text: Option<&str>) -> Result<Option<u8>, Refusal> {
    text.map(|text| match text.as_bytes() {
        [byte] => Ok(*byte),
        _ => Err(Refusal::new(format!("{name} must be one character"))
            .at(name)
            .with_code("options")),
    })
    .transpose()
}

fn content(storage: &Storage, path: &str) -> Result<Cursor<Bytes>, Refusal> {
    let found = storage
        .read(path)?
        .ok_or_else(|| Refusal::new(format!("No file at {path}")).at("path"))?;

    Ok(Cursor::new(found))
}

fn source(location: Location) -> (ScanSources, UnifiedScanArgs) {
    let options = location.options.map(|options| (*options).clone());

    (
        ScanSources::Paths([location.path].into_iter().collect()),
        UnifiedScanArgs {
            cloud_options: options,
            glob: true,
            ..Default::default()
        },
    )
}

fn stream(frame: LazyFrame, location: Location, format: FileWriteFormat) -> Result<(), Refusal> {
    let target = SinkDestination::File {
        target: SinkTarget::Path(location.path),
    };
    let settings = UnifiedSinkArgs {
        mkdir: location.options.is_none(),
        cloud_options: location.options,
        ..Default::default()
    };
    frame
        .sink(target, format, settings)?
        .collect_with_engine(Engine::Streaming)?;

    Ok(())
}

/// Writes rows as CSV, also while they are computed.
pub fn sink_csv(frame: LazyFrame, storage: &Storage, path: &str) -> Result<(), Refusal> {
    csv::Csv.sink(frame, storage, path, &Options::new())
}

/// Writes rows as Parquet while they are computed, so that they never have to fit into the memory.
pub fn sink_parquet(frame: LazyFrame, location: Location) -> Result<(), Refusal> {
    stream(frame, location, FileWriteFormat::Parquet(Arc::default()))
}
