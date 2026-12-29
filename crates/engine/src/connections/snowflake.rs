use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use super::remote::remote_source;
use crate::ops::fields::Multiline;

/// Snowflake.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize, JsonSchema)]
pub struct Snowflake {
    /// Such as `myorg-account123`.
    account: String,
    database: String,
    /// Empty uses the default of the user.
    #[serde(default)]
    warehouse: String,
    /// Empty uses the default of the user.
    #[serde(default)]
    role: String,
    user: String,
    /// A password, or a programmatic access token.
    #[serde(default)]
    password: String,
    /// In the place of a password: a key in PEM format.
    #[serde(default)]
    #[schemars(with = "Multiline")]
    private_key: String,
    /// Only for a private key that is encrypted.
    #[serde(default)]
    private_key_passphrase: String,
}

remote_source!(Snowflake, "snowflake", |own| format!(
    "snowflake://{}/{}",
    own.account, own.database
));
