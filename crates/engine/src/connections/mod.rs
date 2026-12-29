//! Places outside the store: buckets, folders and databases. A new type is a new file, and one line in the list below.
//!
//! What has a good library in Rust is spoken to directly. The others have a driver only for Python, and are asked for
//! their rows there.

mod azure;
mod bigquery;
mod database;
mod databases;
mod databricks;
mod files;
mod formats;
mod gcs;
mod iceberg;
mod local;
mod mysql;
mod oracle;
mod remote;
mod s3;
mod snowflake;
mod sqlserver;

use std::borrow::Cow;

use polars::prelude::LazyFrame;
use schemars::{JsonSchema, Schema, SchemaGenerator, json_schema};
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};

pub use formats::spreadsheet::workbook;
pub use formats::{sink_csv, sink_parquet};

use crate::flow::Place;
use crate::python::Python;
use crate::{Refusal, shape};

/// Something that can be found in a connection.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct Entry {
    pub name: String,
    pub path: String,
    pub kind: EntryKind,
    pub size: Option<u64>,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum EntryKind {
    Directory,
    File,
    Table,
}

/// What every connection can do.
trait Source {
    /// Where it points, without secrets. Part of the fingerprint of what reads from it.
    fn identity(&self) -> String;

    fn scan(&self, place: &Place, python: &dyn Python) -> Result<LazyFrame, Refusal>;

    fn sink(&self, frame: LazyFrame, place: &Place, python: &dyn Python) -> Result<(), Refusal>;

    /// Changes when the data at the place changes. Empty when nobody can tell, and `refresh` decides.
    fn state(&self, _place: &Place, _python: &dyn Python) -> Result<String, Refusal> {
        Ok(String::new())
    }

    fn browse(&self, prefix: &str, python: &dyn Python) -> Result<Vec<Entry>, Refusal>;
}

macro_rules! connections {
    ($($tag:literal => $name:ident($module:ident::$type:ident) hides $secrets:expr),+ $(,)?) => {
        /// A named store or database. The field `type` says which one it is.
        #[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
        #[serde(tag = "type")]
        pub enum Connection {
            $(#[serde(rename = $tag)] $name($module::$type),)+
        }

        impl Connection {
            fn source(&self) -> &dyn Source {
                match self { $(Self::$name(source) => source,)+ }
            }

            pub fn tag(&self) -> &'static str {
                match self { $(Self::$name(_) => $tag,)+ }
            }

            /// The fields that never leave the server.
            pub fn secrets(&self) -> &'static [&'static str] {
                match self { $(Self::$name(_) => $secrets,)+ }
            }

            fn schemas(generator: &mut SchemaGenerator) -> Vec<Schema> {
                vec![$({
                    let settings = $module::$type::json_schema(generator);
                    member($tag, concat!(stringify!($name), "Connection"), $secrets, settings, generator)
                },)+]
            }
        }
    };
}

connections! {
    "local" => Local(local::Local) hides &[],
    "s3" => S3(s3::S3) hides &["secret_access_key"],
    "gcs" => Gcs(gcs::Gcs) hides &["service_account_key"],
    "azure" => Azure(azure::Azure) hides &["account_key"],
    "database" => Database(database::Database) hides &["password"],
    "mysql" => MySql(mysql::MySql) hides &["password"],
    "sqlserver" => SqlServer(sqlserver::SqlServer) hides &["password"],
    "oracle" => Oracle(oracle::Oracle) hides &["password"],
    "snowflake" => Snowflake(snowflake::Snowflake) hides &["password", "private_key", "private_key_passphrase"],
    "bigquery" => BigQuery(bigquery::BigQuery) hides &["service_account_key"],
    "databricks" => Databricks(databricks::Databricks) hides &["token"],
    "iceberg" => Iceberg(iceberg::Iceberg) hides &["credential", "token", "secret_access_key"],
}

impl Connection {
    pub fn parse(value: &Value) -> Result<Self, Vec<Refusal>> {
        shape::read(value)
    }

    pub fn identity(&self) -> String {
        self.source().identity()
    }

    pub fn scan(&self, place: &Place, python: &dyn Python) -> Result<LazyFrame, Refusal> {
        self.source().scan(place, python)
    }

    pub fn sink(&self, frame: LazyFrame, place: &Place, python: &dyn Python) -> Result<(), Refusal> {
        self.source().sink(frame, place, python)
    }

    pub fn state(&self, place: &Place, python: &dyn Python) -> Result<String, Refusal> {
        self.source().state(place, python)
    }

    pub fn browse(&self, prefix: &str, python: &dyn Python) -> Result<Vec<Entry>, Refusal> {
        self.source().browse(prefix, python)
    }
}

impl JsonSchema for Connection {
    fn schema_name() -> Cow<'static, str> {
        "Connection".into()
    }

    fn json_schema(generator: &mut SchemaGenerator) -> Schema {
        shape::family(shape::Chosen::Type, Self::schemas(generator))
    }
}

fn member(tag: &str, name: &str, secrets: &[&str], settings: Schema, generator: &mut SchemaGenerator) -> Schema {
    let mut settings = settings.to_value();
    let mut properties = json!({ "type": { "type": "string", "const": tag, "default": tag } });

    if let (Some(all), Value::Object(own)) = (properties.as_object_mut(), settings["properties"].take()) {
        all.extend(own);
    }

    for secret in secrets {
        properties[*secret]["writeOnly"] = true.into();
    }

    settings["title"] = name.into();
    settings["properties"] = properties;
    settings["additionalProperties"] = false.into();
    generator.definitions_mut().insert(name.to_owned(), settings);

    json_schema!({ "$ref": format!("#/$defs/{name}") })
}

/// The options that have a value. The credentials of the machine stand in for the others.
fn given(options: &[(&str, &str)]) -> Vec<(String, String)> {
    options
        .iter()
        .filter(|(_, value)| !value.is_empty())
        .map(|(name, value)| ((*name).to_owned(), (*value).to_owned()))
        .collect()
}

/// The rows of a single file, in the format that its name says.
pub fn read_file(
    storage: &crate::storage::Storage,
    path: &str,
    options: &serde_json::Map<String, Value>,
) -> Result<LazyFrame, Refusal> {
    match formats::Format::of(path, None)? {
        formats::Format::Native(format) => format.scan(storage, path, options),
        formats::Format::Remote => Err(Refusal::new(format!("{path} has a format that cannot be read here"))),
    }
}
