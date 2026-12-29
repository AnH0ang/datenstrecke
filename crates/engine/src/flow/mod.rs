//! What stands in the files of a project: datasets, notes and the manifest. Transforms and checks have modules of
//! their own.

pub mod dataset;
pub mod duration;
pub mod manifest;
pub mod note;
pub mod place;
pub mod values;

use std::collections::BTreeMap;

use schemars::JsonSchema;

pub use dataset::{Dataset, Holds};
pub use duration::Duration;
pub use manifest::Manifest;
pub use note::Note;
pub use place::Place;
pub use values::Values;

use crate::ops::fields::ByName;
use crate::transforms::Transform;

pub const MANIFEST: &str = "datenstrecke.yaml";

/// The files of a project, by their paths.
pub type Files = BTreeMap<String, String>;

/// One flow file. A dataset needs an entry only for what it does not get from a transform.
#[derive(JsonSchema)]
#[schemars(deny_unknown_fields)]
#[expect(
    dead_code,
    reason = "a file is read node by node, so that one that is broken does not hide the others"
)]
pub struct Flow {
    #[schemars(default)]
    description: String,
    #[schemars(default)]
    datasets: ByName<Dataset>,
    #[schemars(default)]
    transforms: ByName<Transform>,
    /// Remarks that stand on the canvas.
    #[schemars(default)]
    notes: ByName<Note>,
}

/// The paths of the flow files, in the order of the alphabet.
pub fn flow_files(files: &Files) -> impl Iterator<Item = &str> {
    files.keys().map(String::as_str).filter(|path| {
        path.starts_with("flows/")
            && std::path::Path::new(path)
                .extension()
                .is_some_and(|extension| extension == "yaml" || extension == "yml")
    })
}
