use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use super::remote::remote_source;

/// Microsoft SQL Server, or Azure SQL.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize, JsonSchema)]
pub struct SqlServer {
    /// Such as `server.database.windows.net`.
    host: String,
    #[serde(default = "port")]
    port: u16,
    database: String,
    user: String,
    #[serde(default)]
    password: String,
    #[serde(default)]
    encryption: Encryption,
}

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "snake_case")]
#[schemars(inline)]
enum Encryption {
    #[default]
    Preferred,
    Required,
}

const fn port() -> u16 {
    1433
}

remote_source!(SqlServer, "sqlserver", |own| format!(
    "sqlserver://{}:{}/{}",
    own.host, own.port, own.database
));
