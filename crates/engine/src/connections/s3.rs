use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use super::files::{Files, file_source};
use super::given;

/// Amazon S3, or any store that speaks its protocol.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize, JsonSchema)]
pub struct S3 {
    /// Bucket, with an optional prefix such as `lake/raw`.
    bucket: String,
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

impl S3 {
    fn identity(&self) -> String {
        format!("{}|{}", self.endpoint_url, self.address())
    }
}

impl Files for S3 {
    const TYPE: &'static str = "s3";

    fn address(&self) -> String {
        format!("s3://{}", self.bucket)
    }

    fn options(&self) -> Vec<(String, String)> {
        given(&[
            ("aws_access_key_id", &self.access_key_id),
            ("aws_secret_access_key", &self.secret_access_key),
            ("aws_region", &self.region),
            ("aws_endpoint_url", &self.endpoint_url),
            (
                "aws_allow_http",
                if self.endpoint_url.starts_with("http://") {
                    "true"
                } else {
                    ""
                },
            ),
        ])
    }
}

file_source!(S3);
