use std::path::Path;

use super::{Churn, Example, Template};
use crate::flow::{Files, MANIFEST};

/// A manifest, and the Python environment of the churn example.
pub struct Empty;

impl Template for Empty {
    fn name(&self) -> &'static str {
        "empty"
    }

    fn example(&self) -> &'static Example {
        Churn.example()
    }

    fn files(&self, name: &str, source: Option<&Path>) -> Files {
        let mut files = self.example().files(name, source);
        files.retain(|path, _| ["pyproject.toml", "uv.lock", ".gitignore"].contains(&path.as_str()));
        files.insert(
            MANIFEST.to_owned(),
            format!("version: 2\nproject: {name}\ndescription: \"\"\n"),
        );

        files
    }
}
