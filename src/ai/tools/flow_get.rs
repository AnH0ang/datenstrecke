use serde_json::{Value, json};

use super::{Rows, StudioTool};
use crate::access::Scope;

pub const TOOL: StudioTool = StudioTool {
    name: "flow_get",
    description: "All flows of the project as they are on the screen, with edits that nobody has saved yet.\n\n\
        Gives the names of all datasets and transforms, how they connect, the problems, and the YAML of one flow. Read \
        a flow before you change it.",
    parameters,
    scope: Scope::FlowRead,
    changes: false,
    rows: Rows::None,
};

fn parameters() -> Value {
    json!({
        "type": "object",
        "properties": {
            "flow": {
                "type": "string",
                "description": "Such as flows/features.yaml. Empty is the flow that is open",
                "default": "",
            },
        },
    })
}
