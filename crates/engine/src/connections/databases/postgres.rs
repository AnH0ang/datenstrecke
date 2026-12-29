//! PostgreSQL. Rows go both ways through `COPY`, which is many times faster than statements.

use bytes::{Buf, BytesMut};
use futures_util::{SinkExt, TryStreamExt, pin_mut};
use polars::prelude::*;
use tokio_postgres::types::Type;
use tokio_postgres::{Client, Column as Described, Config};
use tokio_postgres_rustls::MakeRustlsConnect;

use super::{failed, homeless, quoted};
use crate::Refusal;
use crate::blocking::wait;

/// The first of January 2000, from which PostgreSQL counts, in days from 1970.
const EPOCH_DAYS: i32 = 10_957;
const EPOCH_MICROS: i64 = EPOCH_DAYS as i64 * 86_400_000_000;

async fn connect(url: &str, password: &str) -> Result<Client, Refusal> {
    let mut config: Config = url.parse().map_err(failed)?;

    if !password.is_empty() {
        config.password(password);
    }

    config
        .application_name("datenstrecke")
        .connect_timeout(std::time::Duration::from_secs(10));
    // A certificate of the machine that cannot be read is no reason to refuse all the others.
    let (tls, _) = MakeRustlsConnect::with_native_certs()
        .map_err(|_| Refusal::new("This machine has no certificates to check a server with").at("connection"))?;
    let (client, connection) = config.connect(tls).await.map_err(failed)?;
    tokio::spawn(connection);

    Ok(client)
}

pub fn read(url: &str, password: &str, statement: &str) -> Result<DataFrame, Refusal> {
    wait(async {
        let client = connect(url, password).await?;
        let described = client
            .prepare(statement)
            .await
            .map_err(|error| failed(error).at("query"))?;
        let columns: Vec<_> = described.columns().iter().map(Reading::of).collect();
        let selected: Vec<_> = columns.iter().map(|column| column.selected.as_str()).collect();
        // An empty selection is valid, and copies rows without fields...
        let copied = format!(
            "COPY (SELECT {} FROM ({statement}) AS rows) TO STDOUT (FORMAT binary)",
            selected.join(", ")
        );
        let stream = client
            .copy_out(&copied)
            .await
            .map_err(|error| failed(error).at("query"))?;
        pin_mut!(stream);

        let mut builders: Vec<_> = columns.iter().map(|column| Builder::new(&column.kind)).collect();
        let mut rows = Rows {
            buffer: BytesMut::new(),
            started: false,
        };

        while let Some(part) = stream.try_next().await.map_err(failed)? {
            rows.buffer.extend_from_slice(&part);
            rows.read(&mut builders)?;
        }

        let columns = columns
            .iter()
            .zip(builders)
            .map(|(column, builder)| builder.finish(column))
            .collect::<PolarsResult<_>>()?;

        Ok(DataFrame::new_infer_height(columns)?)
    })
}

/// How a column is asked for, and what comes back.
struct Reading {
    name: PlSmallStr,
    selected: String,
    kind: Kind,
}

#[derive(Clone, PartialEq)]
enum Kind {
    Bool,
    Int2,
    Int4,
    Int8,
    Oid,
    Float4,
    Float8,
    Text,
    Bytes,
    Date,
    Time,
    Timestamp {
        zoned: bool,
    },
    /// Text that becomes another type once all rows are there.
    Parsed(DataType),
}

impl Reading {
    fn of(column: &Described) -> Self {
        let quoted = format!("\"{}\"", column.name().replace('"', "\"\""));
        let as_text = |kind: Kind| (format!("{quoted}::text"), kind);
        let list = |inner: DataType| {
            (
                format!("to_json({quoted})::text"),
                Kind::Parsed(DataType::List(Box::new(inner))),
            )
        };
        let (selected, kind) = match *column.type_() {
            Type::BOOL => (quoted.clone(), Kind::Bool),
            Type::INT2 => (quoted.clone(), Kind::Int2),
            Type::INT4 => (quoted.clone(), Kind::Int4),
            Type::INT8 => (quoted.clone(), Kind::Int8),
            Type::OID => (quoted.clone(), Kind::Oid),
            Type::FLOAT4 => (quoted.clone(), Kind::Float4),
            Type::FLOAT8 => (quoted.clone(), Kind::Float8),
            Type::TEXT | Type::VARCHAR | Type::BPCHAR | Type::NAME => (quoted.clone(), Kind::Text),
            Type::BYTEA => (quoted.clone(), Kind::Bytes),
            Type::DATE => (quoted.clone(), Kind::Date),
            Type::TIME => (quoted.clone(), Kind::Time),
            Type::TIMESTAMP => (quoted.clone(), Kind::Timestamp { zoned: false }),
            Type::TIMESTAMPTZ => (quoted.clone(), Kind::Timestamp { zoned: true }),
            Type::NUMERIC => match decimal(column.type_modifier()) {
                Some(kind) => as_text(Kind::Parsed(kind)),
                // Without a precision there is no type that holds every value exactly.
                None => (format!("{quoted}::float8"), Kind::Float8),
            },
            Type::INT2_ARRAY | Type::INT4_ARRAY | Type::INT8_ARRAY => list(DataType::Int64),
            Type::FLOAT4_ARRAY | Type::FLOAT8_ARRAY | Type::NUMERIC_ARRAY => list(DataType::Float64),
            Type::BOOL_ARRAY => list(DataType::Boolean),
            Type::TEXT_ARRAY | Type::VARCHAR_ARRAY | Type::UUID_ARRAY => list(DataType::String),
            _ => as_text(Kind::Text),
        };

        Self {
            name: column.name().into(),
            selected: format!("{selected} AS {quoted}"),
            kind,
        }
    }
}

/// `numeric(10, 2)` packs both numbers into one.
fn decimal(modifier: i32) -> Option<DataType> {
    let packed = modifier.checked_sub(4).filter(|packed| *packed >= 0)?;
    let (precision, scale) = (
        usize::try_from(packed >> 16).ok()?,
        usize::try_from(packed & 0x7ff).ok()?,
    );

    (precision <= 38 && scale <= precision).then_some(DataType::Decimal(precision, scale))
}

/// The binary format of `COPY`: a header, then the fields of each row with their length in front.
struct Rows {
    buffer: BytesMut,
    started: bool,
}

impl Rows {
    /// Reads every row that is complete. What is left waits for the next part.
    fn read(&mut self, builders: &mut [Builder]) -> Result<(), Refusal> {
        const HEADER: usize = 19;

        if !self.started {
            if self.buffer.len() < HEADER {
                return Ok(());
            }

            let extension = u32::from_be_bytes(self.buffer[15..HEADER].try_into().unwrap_or_default()) as usize;

            if self.buffer.len() < HEADER + extension {
                return Ok(());
            }

            self.buffer.advance(HEADER + extension);
            self.started = true;
        }

        while let Some(end) = self.row_end() {
            let row = self.buffer.split_to(end);
            let mut rest = &row[2..];

            for builder in builders.iter_mut() {
                let length = rest.get_i32();

                if let Ok(length) = usize::try_from(length) {
                    builder.push(&rest[..length])?;
                    rest.advance(length);
                } else {
                    builder.push_null();
                }
            }
        }

        Ok(())
    }

    /// Where the next row ends, if all of it is there. The end of the data is a row of -1 fields.
    fn row_end(&self) -> Option<usize> {
        let field = |at: usize| Some(i32::from_be_bytes(self.buffer.get(at..at + 4)?.try_into().ok()?));
        let count = i16::from_be_bytes(self.buffer.get(..2)?.try_into().ok()?);
        let mut end = 2;

        if count < 0 {
            return None;
        }

        for _ in 0..count {
            end += 4 + usize::try_from(field(end)?).unwrap_or_default();
        }

        (self.buffer.len() >= end).then_some(end)
    }
}

enum Builder {
    Bool(Vec<Option<bool>>),
    Int2(Vec<Option<i16>>),
    Int4(Vec<Option<i32>>),
    Int8(Vec<Option<i64>>),
    Oid(Vec<Option<u32>>),
    Float4(Vec<Option<f32>>),
    Float8(Vec<Option<f64>>),
    Text(StringChunkedBuilder),
    Bytes(BinaryChunkedBuilder),
}

impl Builder {
    fn new(kind: &Kind) -> Self {
        match kind {
            Kind::Bool => Self::Bool(Vec::new()),
            Kind::Int2 => Self::Int2(Vec::new()),
            Kind::Int4 | Kind::Date => Self::Int4(Vec::new()),
            Kind::Int8 | Kind::Time | Kind::Timestamp { .. } => Self::Int8(Vec::new()),
            Kind::Oid => Self::Oid(Vec::new()),
            Kind::Float4 => Self::Float4(Vec::new()),
            Kind::Float8 => Self::Float8(Vec::new()),
            Kind::Text | Kind::Parsed(_) => Self::Text(StringChunkedBuilder::new(PlSmallStr::EMPTY, 0)),
            Kind::Bytes => Self::Bytes(BinaryChunkedBuilder::new(PlSmallStr::EMPTY, 0)),
        }
    }

    fn push(&mut self, mut field: &[u8]) -> Result<(), Refusal> {
        match self {
            Self::Bool(values) => values.push(Some(field.first() == Some(&1))),
            Self::Int2(values) => values.push(Some(field.get_i16())),
            Self::Int4(values) => values.push(Some(field.get_i32())),
            Self::Int8(values) => values.push(Some(field.get_i64())),
            Self::Oid(values) => values.push(Some(field.get_u32())),
            Self::Float4(values) => values.push(Some(field.get_f32())),
            Self::Float8(values) => values.push(Some(field.get_f64())),
            Self::Text(values) => values.append_value(std::str::from_utf8(field).map_err(failed)?),
            Self::Bytes(values) => values.append_value(field),
        }

        Ok(())
    }

    fn push_null(&mut self) {
        match self {
            Self::Bool(values) => values.push(None),
            Self::Int2(values) => values.push(None),
            Self::Int4(values) => values.push(None),
            Self::Int8(values) => values.push(None),
            Self::Oid(values) => values.push(None),
            Self::Float4(values) => values.push(None),
            Self::Float8(values) => values.push(None),
            Self::Text(values) => values.append_null(),
            Self::Bytes(values) => values.append_null(),
        }
    }

    fn finish(self, column: &Reading) -> PolarsResult<Column> {
        let name = column.name.clone();
        let found = match self {
            Self::Bool(values) => Series::new(name, values),
            Self::Int2(values) => Series::new(name, values),
            Self::Int4(values) => Series::new(name, values),
            Self::Int8(values) => Series::new(name, values),
            Self::Oid(values) => Series::new(name, values),
            Self::Float4(values) => Series::new(name, values),
            Self::Float8(values) => Series::new(name, values),
            Self::Text(values) => values.finish().into_series().with_name(name),
            Self::Bytes(values) => values.finish().into_series().with_name(name),
        };

        Ok(match &column.kind {
            Kind::Date => (found + EPOCH_DAYS).cast(&DataType::Date)?.into_column(),
            Kind::Time => (found * 1_000i64).cast(&DataType::Time)?.into_column(),
            Kind::Timestamp { zoned } => {
                let zone = zoned.then_some(TimeZone::UTC);

                (found + EPOCH_MICROS)
                    .cast(&DataType::Datetime(TimeUnit::Microseconds, zone))?
                    .into_column()
            }
            Kind::Parsed(kind @ DataType::List(_)) => {
                let name = column.name.clone();
                let read = col(name.clone()).str().json_decode(kind.clone());

                DataFrame::new_infer_height(vec![found.into_column()])?
                    .lazy()
                    .select([read])
                    .collect()?
                    .column(&name)?
                    .clone()
            }
            Kind::Parsed(kind) => found.strict_cast(kind)?.into_column(),
            _ => found.into_column(),
        })
    }
}

fn type_of(name: &str, kind: &DataType) -> Result<String, Refusal> {
    Ok(match kind {
        DataType::Boolean => "boolean".to_owned(),
        DataType::Int8 | DataType::Int16 | DataType::UInt8 => "smallint".to_owned(),
        DataType::Int32 | DataType::UInt16 => "integer".to_owned(),
        DataType::Int64 | DataType::UInt32 => "bigint".to_owned(),
        DataType::Float32 => "real".to_owned(),
        DataType::Float64 => "double precision".to_owned(),
        DataType::Decimal(precision, scale) => format!("numeric({precision}, {scale})"),
        DataType::String => "text".to_owned(),
        DataType::Binary => "bytea".to_owned(),
        DataType::Date => "date".to_owned(),
        DataType::Time => "time".to_owned(),
        DataType::Datetime(_, None) => "timestamp".to_owned(),
        DataType::Datetime(_, Some(_)) => "timestamptz".to_owned(),
        kind => return Err(homeless(name, kind)),
    })
}

/// Without quotes, PostgreSQL reads every name in small letters. It stays that way with them.
pub fn named(table: &str) -> String {
    quoted(&table.to_lowercase(), '"')
}

/// Replaces a table, or appends to it. A table that is missing is created. All of it happens at once, or nothing.
pub fn write(url: &str, password: &str, frame: DataFrame, table: &str, replace: bool) -> Result<(), Refusal> {
    let quoted = |name: &str| format!("\"{}\"", name.replace('"', "\"\""));
    let place = named(table);
    let columns: Vec<_> = frame
        .schema()
        .iter()
        .map(|(name, kind)| Ok(format!("{} {}", quoted(name), type_of(name, kind)?)))
        .collect::<Result<_, Refusal>>()?;
    let names: Vec<_> = frame.get_column_names().into_iter().map(|name| quoted(name)).collect();
    // `\N` without quotes is null. Every text has quotes, also one that reads the same.
    let mut lines = Vec::new();
    let mut frame = as_text(frame)?;
    CsvWriter::new(&mut lines)
        .include_header(false)
        .with_null_value("\\N".into())
        .with_quote_style(QuoteStyle::NonNumeric)
        .finish(&mut frame)?;

    wait(async {
        let mut client = connect(url, password).await?;
        let work = client.transaction().await.map_err(failed)?;

        if replace {
            work.batch_execute(&format!("DROP TABLE IF EXISTS {place}"))
                .await
                .map_err(failed)?;
        }

        work.batch_execute(&format!("CREATE TABLE IF NOT EXISTS {place} ({})", columns.join(", ")))
            .await
            .map_err(failed)?;
        let copied = format!(
            "COPY {place} ({}) FROM STDIN (FORMAT csv, NULL '\\N')",
            names.join(", ")
        );
        let target = work.copy_in(&copied).await.map_err(failed)?;
        pin_mut!(target);
        target.send(bytes::Bytes::from(lines)).await.map_err(failed)?;
        target.close().await.map_err(failed)?;

        work.commit().await.map_err(failed)
    })
}

/// What CSV has no form for that PostgreSQL knows: bytes become `\x0aff`, and a time names its zone.
fn as_text(frame: DataFrame) -> PolarsResult<DataFrame> {
    let schema = frame.schema().clone();
    let columns = schema.iter().filter_map(|(name, kind)| {
        let column = col(name.clone());

        match kind {
            DataType::Binary => Some((lit("\\x") + column.binary().hex_encode()).alias(name.clone())),
            DataType::Datetime(_, Some(_)) => Some(column.dt().to_string("%Y-%m-%dT%H:%M:%S%.6f%:z")),
            _ => None,
        }
    });

    frame.lazy().with_columns(columns.collect::<Vec<_>>()).collect()
}

pub const TABLES: &str = "SELECT table_schema || '.' || table_name AS name FROM information_schema.tables \
                          WHERE table_schema NOT IN ('information_schema', 'pg_catalog')";
