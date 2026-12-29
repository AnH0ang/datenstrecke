use polars::prelude::*;
use serde::Deserialize;

use super::{Native, Options, character, settings, stream};
use crate::Refusal;
use crate::storage::Storage;

pub struct Csv;

#[derive(Default, Deserialize)]
#[serde(default, deny_unknown_fields)]
struct Reading {
    separator: Option<String>,
    quote_char: Option<String>,
    comment_prefix: Option<String>,
    has_header: Option<bool>,
    skip_rows: usize,
    skip_lines: usize,
    skip_rows_after_header: usize,
    null_values: Option<Nulls>,
    encoding: Option<Encoding>,
    decimal_comma: bool,
    try_parse_dates: bool,
    ignore_errors: bool,
    truncate_ragged_lines: bool,
    infer_schema_length: Option<usize>,
    /// `false` reads every column as text.
    infer_schema: Option<bool>,
    missing_utf8_is_empty_string: bool,
    include_file_paths: Option<String>,
    n_rows: Option<usize>,
}

#[derive(Deserialize)]
#[serde(untagged)]
enum Nulls {
    One(String),
    Many(Vec<String>),
}

#[derive(Deserialize)]
enum Encoding {
    #[serde(rename = "utf8")]
    Utf8,
    #[serde(rename = "utf8-lossy")]
    Lossy,
}

#[derive(Default, Deserialize)]
#[serde(default, deny_unknown_fields)]
struct Writing {
    separator: Option<String>,
    quote_char: Option<String>,
    include_header: Option<bool>,
    include_bom: bool,
    null_value: String,
    decimal_comma: bool,
    float_precision: Option<usize>,
    date_format: Option<String>,
    datetime_format: Option<String>,
    time_format: Option<String>,
}

impl Native for Csv {
    fn scan(&self, storage: &Storage, path: &str, options: &Options) -> Result<LazyFrame, Refusal> {
        let (reading, location): (Reading, _) = (settings(options)?, storage.location(path));
        let separator = character("separator", reading.separator.as_deref())?;
        let quote = character("quote_char", reading.quote_char.as_deref())?;
        let sample = if reading.infer_schema == Some(false) {
            0
        } else {
            reading.infer_schema_length.unwrap_or(100)
        };
        let nulls = reading.null_values.map(|nulls| match nulls {
            Nulls::One(text) => NullValues::AllColumnsSingle(text.into()),
            Nulls::Many(texts) => NullValues::AllColumns(texts.into_iter().map(Into::into).collect()),
        });
        let usual = if path.to_lowercase().ends_with(".tsv") {
            b'\t'
        } else {
            b','
        };

        Ok(LazyCsvReader::new(location.path)
            .with_cloud_options(location.options.map(|options| (*options).clone()))
            .with_separator(separator.unwrap_or(usual))
            .with_quote_char(Some(quote.unwrap_or(b'"')))
            .with_comment_prefix(reading.comment_prefix.map(Into::into))
            .with_has_header(reading.has_header.unwrap_or(true))
            .with_skip_rows(reading.skip_rows)
            .with_skip_lines(reading.skip_lines)
            .with_skip_rows_after_header(reading.skip_rows_after_header)
            .with_null_values(nulls)
            .with_missing_is_null(!reading.missing_utf8_is_empty_string)
            .with_encoding(match reading.encoding {
                Some(Encoding::Lossy) => CsvEncoding::LossyUtf8,
                Some(Encoding::Utf8) | None => CsvEncoding::Utf8,
            })
            .with_decimal_comma(reading.decimal_comma)
            .with_try_parse_dates(reading.try_parse_dates)
            .with_ignore_errors(reading.ignore_errors)
            .with_truncate_ragged_lines(reading.truncate_ragged_lines)
            .with_infer_schema_length(Some(sample))
            .with_include_file_paths(reading.include_file_paths.map(Into::into))
            .with_n_rows(reading.n_rows)
            .finish()?)
    }

    fn sink(&self, frame: LazyFrame, storage: &Storage, path: &str, options: &Options) -> Result<(), Refusal> {
        let writing: Writing = settings(options)?;
        let usual = if path.to_lowercase().ends_with(".tsv") {
            b'\t'
        } else {
            b','
        };
        let serialize_options = SerializeOptions {
            separator: character("separator", writing.separator.as_deref())?.unwrap_or(usual),
            quote_char: character("quote_char", writing.quote_char.as_deref())?.unwrap_or(b'"'),
            null: writing.null_value.into(),
            decimal_comma: writing.decimal_comma,
            float_precision: writing.float_precision,
            date_format: writing.date_format.map(Into::into),
            datetime_format: writing.datetime_format.map(Into::into),
            time_format: writing.time_format.map(Into::into),
            ..Default::default()
        };
        let format = FileWriteFormat::Csv(CsvWriterOptions {
            include_bom: writing.include_bom,
            include_header: writing.include_header.unwrap_or(true),
            serialize_options: Arc::new(serialize_options),
            ..Default::default()
        });

        stream(frame, storage.location(path), format)
    }
}
