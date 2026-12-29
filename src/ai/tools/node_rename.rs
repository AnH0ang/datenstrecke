use serde_json::{Value, json};

use super::{Rows, StudioTool};
use crate::access::Scope;

pub const TOOL: StudioTool = StudioTool {
    name: "node_rename",
    description: "Rename a dataset or a transform, in every place that names it.",
    parameters,
    scope: Scope::FlowWrite,
    changes: true,
    rows: Rows::None,
};

fn parameters() -> Value {
    json!({
        "type": "object",
        "properties": {
            "name": { "type": "string" },
            "to": {
                "type": "string",
                "description": "Lower-case letters, digits and _, starting with a letter",
            },
        },
        "required": ["name", "to"],
    })
}
