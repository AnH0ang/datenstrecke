use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use super::files::{Files, file_source};

/// A directory visible to the workers.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize, JsonSchema)]
pub struct Local {
    /// The directory.
    root: String,
}

impl Local {
    fn identity(&self) -> String {
        self.root.clone()
    }
}

impl Files for Local {
    const TYPE: &'static str = "local";

    fn address(&self) -> String {
        self.root.clone()
    }
}

file_source!(Local);
