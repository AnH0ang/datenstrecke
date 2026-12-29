use serde_json::{Value, json};

use super::{Rows, StudioTool};
use crate::access::Scope;

pub const TOOL: StudioTool = StudioTool {
    name: "nodes_set",
    description: "Add datasets and transforms to a flow, or replace them. All others stay as they are.\n\n\
        `yaml` is a part of a flow file: `datasets`, `transforms` or both, with whole definitions. To change a node, \
        give its whole new definition. A dataset that a transform writes needs an entry only if it has settings, such \
        as checks. The edit is on the canvas at once, and the person can undo it. The answer has the problems that are \
        left and the columns of what was set. If there is an error, repair it with another call. Python code in `code` \
        waits until the person has read it and allowed it.",
    parameters,
    scope: Scope::FlowWrite,
    changes: true,
    rows: Rows::None,
};

fn parameters() -> Value {
    json!({
        "type": "object",
        "properties": {
            "yaml": { "type": "string", "description": "datasets: and transforms: with the nodes to set" },
            "flow": {
                "type": "string",
                "description": "The file for new nodes. Empty is the flow that is open",
                "default": "",
            },
        },
        "required": ["yaml"],
    })
}
