use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use super::remote::remote_source;

/// The tables of Unity Catalog, through a SQL warehouse of Databricks.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize, JsonSchema)]
pub struct Databricks {
    /// Such as `dbc-a1b2345c-d6e7.cloud.databricks.com`.
    host: String,
    /// Of the SQL warehouse, such as `/sql/1.0/warehouses/a1b234c567d8e9fa`.
    http_path: String,
    /// The catalog of the tables that name no other one, such as `main`.
    catalog: String,
    /// An access token of a user or a service principal.
    #[serde(default)]
    token: String,
    /// Only to write: a volume for uploads, such as `main.default.staging`.
    #[serde(default)]
    #[schemars(regex(pattern = r"^(\w+\.\w+\.\w+)?$"))]
    volume: String,
}

remote_source!(Databricks, "databricks", |own| format!(
    "databricks://{}/{}",
    own.host, own.catalog
));
