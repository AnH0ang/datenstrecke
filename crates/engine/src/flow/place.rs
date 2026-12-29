use schemars::JsonSchema;
use serde::{Deserialize, Serialize};
use serde_json::{Map, Value};

use super::Duration;
use crate::Refusal;
use crate::expression::Context;

/// Where a dataset lives outside the store, and how it is read or written there.
#[derive(Clone, Debug, Default, PartialEq, Serialize, Deserialize, JsonSchema)]
#[serde(default)]
pub struct Place {
    /// The connection it lives in, which makes it external.
    pub connection: Option<String>,
    /// A file, or to read a pattern such as `events/*.parquet`.
    pub path: Option<String>,
    /// A table of a database, or of an Iceberg catalog.
    pub table: Option<String>,
    /// To read: a query that runs in the database.
    pub query: Option<String>,
    /// Inferred from the file extension when omitted.
    pub format: Option<Format>,
    /// Settings of the format, such as `separator` for CSV.
    pub options: Map<String, Value>,
    /// To read from a database: `always`, `never` or an interval such as `1h`.
    pub refresh: Refresh,
    /// How a transform writes it.
    pub mode: Mode,
    /// Key columns for merge.
    pub keys: Vec<String>,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "snake_case")]
pub enum Format {
    Parquet,
    Csv,
    Ndjson,
    Ipc,
    Delta,
    Iceberg,
    Lance,
    Lines,
    Json,
    Excel,
    Ods,
    Avro,
}

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "snake_case")]
pub enum Mode {
    #[default]
    Replace,
    Append,
    Merge,
}

impl Mode {
    pub const fn name(self) -> &'static str {
        match self {
            Self::Replace => "replace",
            Self::Append => "append",
            Self::Merge => "merge",
        }
    }
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize, JsonSchema)]
#[serde(untagged)]
pub enum Refresh {
    When(When),
    Every(Duration),
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "snake_case")]
#[schemars(inline)]
pub enum When {
    Always,
    Never,
}

impl Default for Refresh {
    fn default() -> Self {
        Self::When(When::Always)
    }
}

impl Place {
    /// The place with its variables filled in.
    pub fn filled(&self, context: &Context) -> Result<Self, Refusal> {
        Ok(Self {
            path: self.path.as_deref().map(|path| context.text(path)).transpose()?,
            query: self.query.as_deref().map(|query| context.render(query)).transpose()?,
            ..self.clone()
        })
    }

    /// The first setting that only makes sense with a connection.
    fn lost(&self) -> Option<&'static str> {
        let usual = Self::default();

        [
            ("path", self.path != usual.path),
            ("table", self.table != usual.table),
            ("query", self.query != usual.query),
            ("format", self.format != usual.format),
            ("options", self.options != usual.options),
            ("refresh", self.refresh != usual.refresh),
            ("mode", self.mode != usual.mode),
            ("keys", self.keys != usual.keys),
        ]
        .into_iter()
        .find_map(|(name, given)| given.then_some(name))
    }

    /// What does not fit together.
    pub fn problem(&self) -> Option<Refusal> {
        let refused = |message: String, field: &str| Some(Refusal::new(message).at(field));

        if self.connection.is_none() {
            return self
                .lost()
                .and_then(|name| refused(format!("{name} needs a connection"), name));
        }

        if [&self.path, &self.table, &self.query].into_iter().flatten().count() != 1 {
            return refused("Give one of path, table or query".into(), "connection");
        }

        if self.mode == Mode::Merge && self.keys.is_empty() {
            return refused("merge needs keys".into(), "keys");
        }

        None
    }
}
