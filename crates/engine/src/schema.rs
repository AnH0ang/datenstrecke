//! The JSON Schemas of the file format, for editors and for the forms of the Studio.

use schemars::JsonSchema;
use serde_json::Value;

use crate::checks::Check;
use crate::connections::Connection;
use crate::flow::{Dataset, Manifest, Note};
use crate::ops::fields::ByName;
use crate::shape::schema_of;
use crate::transforms::Transform;

/// One flow file. A dataset needs an entry only for what it does not get from a transform.
#[derive(JsonSchema)]
#[schemars(deny_unknown_fields)]
#[expect(dead_code, reason = "only its schema is needed, because a flow is read node by node")]
struct Flow {
    #[schemars(default)]
    description: String,
    #[schemars(default)]
    datasets: ByName<Dataset>,
    #[schemars(default)]
    transforms: ByName<Transform>,
    /// Texts on the canvas.
    #[schemars(default)]
    notes: ByName<Note>,
}

pub fn flow() -> Value {
    schema_of::<Flow>("Flow")
}

pub fn manifest() -> Value {
    schema_of::<Manifest>("Manifest")
}

pub fn connection() -> Value {
    schema_of::<Connection>("datenstrecke connection")
}

pub fn check() -> Value {
    schema_of::<Check>("datenstrecke check")
}
