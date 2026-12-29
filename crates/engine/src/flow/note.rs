use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use crate::ops::Color;
use crate::ops::fields::Named;

/// A remark on the canvas. It changes nothing in a build.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct Note {
    /// What it says.
    pub text: String,
    /// The dataset or the transform that it stands beside.
    #[schemars(with = "Option<Named>")]
    pub near: Option<String>,
    #[serde(default = "yellow")]
    pub color: Color,
}

const fn yellow() -> Color {
    Color::Yellow
}
