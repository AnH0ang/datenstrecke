use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use super::files::{Files, file_source};
use super::given;
use crate::ops::fields::Multiline;

/// Google Cloud Storage.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize, JsonSchema)]
pub struct Gcs {
    /// Bucket, with an optional prefix.
    bucket: String,
    /// The JSON key. Empty uses the machine's credentials.
    #[serde(default)]
    #[schemars(with = "Multiline")]
    service_account_key: String,
}

impl Gcs {
    fn identity(&self) -> String {
        self.address()
    }
}

impl Files for Gcs {
    const TYPE: &'static str = "gcs";

    fn address(&self) -> String {
        format!("gs://{}", self.bucket)
    }

    fn options(&self) -> Vec<(String, String)> {
        given(&[("google_service_account_key", &self.service_account_key)])
    }
}

file_source!(Gcs);
