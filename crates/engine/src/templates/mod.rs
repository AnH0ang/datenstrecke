//! Starting points for a project, one per file. The example projects of the repository are two of them.
//!
//! Their files are a part of the program, so an installed one needs no folder to read them from.

#![expect(
    clippy::cast_possible_truncation,
    clippy::cast_possible_wrap,
    clippy::cast_precision_loss,
    clippy::cast_sign_loss,
    reason = "The example data counts days, bikes and customers, which fit any type"
)]

mod bikeshare;
mod bikeshare_data;
mod bikeshare_reports;
mod chance;
mod churn;
mod churn_data;
mod empty;
mod example;
mod writing;

use std::path::Path;

use serde_json::Value;

pub use bikeshare::Bikeshare;
pub use churn::Churn;
pub use empty::Empty;
pub use example::{Example, described};

use crate::Refusal;
use crate::flow::Files;

/// What a connection means in `prod`, and in the environment of every branch.
#[derive(Clone, Debug, PartialEq)]
pub struct Bindings {
    pub prod: Value,
    pub dev: Value,
}

/// A starting point for a project: its files, its demo data and the connections that lead there.
pub trait Template: Send + Sync {
    fn name(&self) -> &'static str;

    /// Where its files come from.
    fn example(&self) -> &'static Example;

    /// The files of a new project.
    ///
    /// `source` is the folder where the project finds the Python package of datenstrecke. Without it, the project takes
    /// the package from `PyPI`.
    fn files(&self, name: &str, source: Option<&Path>) -> Files {
        self.example().files(name, source)
    }

    /// Writes the demo data. `uploads` is where the built-in connection `project` leads.
    fn seed(&self, _folder: &Path, _uploads: &Path) -> Result<(), Refusal> {
        Ok(())
    }

    /// The connections of a project on the server. `folder` is where the demo data was written, and where the roots of
    /// `local` connections start.
    fn connections(&self, _folder: &Path) -> Vec<(&'static str, Bindings)> {
        Vec::new()
    }
}

pub const TEMPLATES: [&dyn Template; 3] = [&Empty, &Churn, &Bikeshare];

pub fn find(name: &str) -> Option<&'static dyn Template> {
    TEMPLATES.into_iter().find(|template| template.name() == name)
}

/// The same folder in every environment.
fn shared(root: &str) -> Bindings {
    let binding = serde_json::json!({ "type": "local", "root": root });

    Bindings {
        prod: binding.clone(),
        dev: binding,
    }
}

/// A folder of its own for each environment, so that a branch never writes into `prod`.
fn separate(root: &str) -> Bindings {
    let below = |environment: &str| serde_json::json!({ "type": "local", "root": format!("{root}/{environment}") });

    Bindings {
        prod: below("prod"),
        dev: below("dev"),
    }
}

fn unwritable(path: &Path, error: impl std::fmt::Display) -> Refusal {
    Refusal::new(format!("{}: {error}", path.display())).with_code("storage")
}
