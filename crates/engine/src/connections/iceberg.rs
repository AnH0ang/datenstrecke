use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use super::remote::remote_source;

/// The tables of an Apache Iceberg catalog, such as Polaris, Lakekeeper, Unity Catalog or AWS Glue.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize, JsonSchema)]
pub struct Iceberg {
    /// Address of the catalog, such as `https://catalog.example.com/api/catalog`.
    uri: String,
    /// The warehouse in the catalog.
    #[serde(default)]
    warehouse: String,
    /// Client ID and secret, as `ID:SECRET`.
    #[serde(default)]
    credential: String,
    /// A bearer token, in the place of a credential.
    #[serde(default)]
    token: String,
    /// What the credential asks for, such as `PRINCIPAL_ROLE:ALL` for Polaris.
    #[serde(default)]
    scope: String,
    /// Where the credential gets its token. Empty asks the catalog.
    #[serde(default)]
    token_url: String,
    /// Only when the catalog gives no access to its bucket, like the rest.
    #[serde(default)]
    region: String,
    /// Only for stores other than AWS.
    #[serde(default)]
    endpoint_url: String,
    /// Empty uses the credentials of the machine.
    #[serde(default)]
    access_key_id: String,
    #[serde(default)]
    secret_access_key: String,
}

remote_source!(
    Iceberg,
    "iceberg",
    |own| format!("{}|{}", own.uri, own.warehouse),
    state
);
