//! The rows of a snapshot as a file for somebody to keep.

use std::path::Path;

use polars::prelude::*;
use serde::{Deserialize, Serialize};

use crate::Refusal;
use crate::connections::{sink_csv, sink_parquet, workbook};
use crate::storage::Storage;
use crate::store::{Manifest, Store};

/// Rows that fit on a sheet of Excel below the header.
const SHEET: u64 = 1_048_575;
/// Characters that fit into a cell of Excel.
const CELL: u32 = 32_767;

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Ending {
    #[default]
    Parquet,
    Csv,
    Xlsx,
}

impl Ending {
    pub const fn name(self) -> &'static str {
        match self {
            Self::Parquet => "parquet",
            Self::Csv => "csv",
            Self::Xlsx => "xlsx",
        }
    }

    pub const fn media(self) -> &'static str {
        match self {
            Self::Parquet => "application/vnd.apache.parquet",
            Self::Csv => "text/csv; charset=utf-8",
            Self::Xlsx => "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        }
    }
}

/// Writes the rows to a file on the disk. Parquet and CSV are written while they are read, whatever their size.
pub fn write(store: &Store, manifest: &Manifest, ending: Ending, target: &Path) -> Result<(), Refusal> {
    let (rows, frame) = (manifest.rows().unwrap_or_default(), store.scan(manifest)?);
    let folder = Storage::disk(target.parent().unwrap_or(Path::new(".")));
    let name = target.file_name().unwrap_or_default().to_string_lossy();

    match ending {
        Ending::Parquet => sink_parquet(frame, folder.location(&name)),
        Ending::Csv => sink_csv(flat(frame)?, &folder, &name),
        Ending::Xlsx if rows > SHEET => {
            let message = format!(
                "{} has {rows} rows, and Excel takes {SHEET}. Download it as CSV or Parquet",
                manifest.node
            );

            Err(Refusal::new(message).with_code("too_many_rows"))
        }
        Ending::Xlsx => {
            let text = dtype_col(&DataType::String).as_selector().as_expr();
            let frame = flat(frame)?.with_columns([text.str().head(lit(CELL))]).collect()?;

            folder.write(&name, workbook(&frame)?)
        }
    }
}

/// Lists and structs as JSON and bytes as Base64, because a cell holds one value.
fn flat(mut frame: LazyFrame) -> Result<LazyFrame, Refusal> {
    let schema = frame.collect_schema()?;
    let mut told = Vec::new();

    for (name, kind) in schema.iter() {
        let column = col(name.clone());

        if kind.is_nested() {
            // A list is JSON only as a part of a struct, `{"v":[1,2]}`, and the part is cut out of it.
            let whole = as_struct(vec![column.alias("v")]).struct_().json_encode();
            told.push(
                whole
                    .str()
                    .slice(lit(5), lit(NULL))
                    .str()
                    .head(lit(-1))
                    .alias(name.clone()),
            );
        } else if *kind == DataType::Binary {
            told.push(column.binary().base64_encode());
        }
    }

    Ok(frame.with_columns(told))
}
