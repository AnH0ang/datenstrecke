use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use super::remote::remote_source;

/// Oracle Database, without the client of Oracle.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize, JsonSchema)]
pub struct Oracle {
    /// Such as `db.example.com`.
    host: String,
    #[serde(default = "port")]
    port: u16,
    /// The service of the database, such as `FREEPDB1`.
    service_name: String,
    user: String,
    #[serde(default)]
    password: String,
    /// `verified` uses TLS and checks the certificate of the server.
    #[serde(default)]
    encryption: Encryption,
}

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "snake_case")]
#[schemars(inline)]
enum Encryption {
    #[default]
    None,
    Verified,
}

const fn port() -> u16 {
    1521
}

remote_source!(Oracle, "oracle", |own| format!(
    "oracle://{}:{}/{}",
    own.host, own.port, own.service_name
));
