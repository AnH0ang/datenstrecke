use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use super::remote::remote_source;
use crate::ops::fields::Multiline;

/// Google `BigQuery`.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize, JsonSchema)]
pub struct BigQuery {
    /// Runs and pays for the queries, and holds the tables that name no other project.
    project: String,
    /// Such as `EU`. Empty takes the one of the tables that are read.
    #[serde(default)]
    location: String,
    /// The JSON key. Empty uses the machine's credentials.
    #[serde(default)]
    #[schemars(with = "Multiline")]
    service_account_key: String,
}

remote_source!(BigQuery, "bigquery", |own| format!("bigquery://{}", own.project));
