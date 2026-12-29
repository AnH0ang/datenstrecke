use serde_json::{Value, json};

use super::{Rows, StudioTool};
use crate::access::Scope;

pub const TOOL: StudioTool = StudioTool {
    name: "connection_list",
    description: "The connections that datasets can be read from: databases, buckets and folders. `project` holds \
        uploads.",
    parameters,
    scope: Scope::ConnectionRead,
    changes: false,
    rows: Rows::None,
};

fn parameters() -> Value {
    json!({ "type": "object", "properties": {} })
}
