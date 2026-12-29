use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use super::files::{Files, file_source};
use super::given;

/// Azure Blob Storage and Data Lake Storage.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize, JsonSchema)]
pub struct Azure {
    /// Container, with an optional prefix.
    container: String,
    account_name: String,
    /// Empty uses the credentials of the machine.
    #[serde(default)]
    account_key: String,
}

impl Azure {
    fn identity(&self) -> String {
        format!("{}|{}", self.account_name, self.address())
    }
}

impl Files for Azure {
    const TYPE: &'static str = "azure";

    fn address(&self) -> String {
        format!("az://{}", self.container)
    }

    fn options(&self) -> Vec<(String, String)> {
        given(&[
            ("azure_storage_account_name", &self.account_name),
            ("azure_storage_account_key", &self.account_key),
        ])
    }
}

file_source!(Azure);
