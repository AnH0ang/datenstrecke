use serde_json::{Value, json};

use super::{Rows, StudioTool};
use crate::access::Scope;

pub const TOOL: StudioTool = StudioTool {
    name: "nodes_delete",
    description: "Delete datasets and transforms. A transform takes along what it writes, and a dataset the transform \
        before it.",
    parameters,
    scope: Scope::FlowWrite,
    changes: true,
    rows: Rows::None,
};

fn parameters() -> Value {
    json!({
        "type": "object",
        "properties": {
            "names": { "type": "array", "items": { "type": "string" }, "minItems": 1 },
        },
        "required": ["names"],
    })
}
