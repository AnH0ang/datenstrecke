use serde_json::{Value, json};

use super::{Rows, StudioTool};
use crate::access::Scope;

pub const TOOL: StudioTool = StudioTool {
    name: "preview_create",
    description: "The first rows of a dataset, or of what a transform would write, with the edits that are not saved \
        yet.\n\n\
        The rows are computed from a sample, so sums and counts in them can differ from those of a build.",
    parameters,
    scope: Scope::DatasetPreview,
    changes: false,
    rows: Rows::All,
};

fn parameters() -> Value {
    json!({
        "type": "object",
        "properties": {
            "node": { "type": "string" },
            "rows": { "type": "integer", "minimum": 1, "maximum": 50, "default": 10 },
        },
        "required": ["node"],
    })
}
