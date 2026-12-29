use serde_json::{Value, json};

use super::{Rows, StudioTool};
use crate::access::Scope;

pub const TOOL: StudioTool = StudioTool {
    name: "connection_browse",
    description: "Files and tables of a connection, to find what a new dataset should read.",
    parameters,
    scope: Scope::ConnectionRead,
    changes: false,
    rows: Rows::None,
};

fn parameters() -> Value {
    json!({
        "type": "object",
        "properties": {
            "connection": { "type": "string" },
            "prefix": {
                "type": "string",
                "description": "A folder, or the start of the name of a table",
                "default": "",
            },
        },
        "required": ["connection"],
    })
}
