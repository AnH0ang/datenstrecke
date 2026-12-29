use serde_json::{Value, json};

use super::{Rows, StudioTool};
use crate::access::Scope;

pub const TOOL: StudioTool = StudioTool {
    name: "dataset_get",
    description: "The columns of a dataset with their types, and statistics if it was built.",
    parameters,
    scope: Scope::DatasetRead,
    changes: false,
    rows: Rows::Some(without_values),
};

fn parameters() -> Value {
    json!({
        "type": "object",
        "properties": { "name": { "type": "string" } },
        "required": ["name"],
    })
}

/// Statistics that are values of single rows, such as the name or the salary that comes first and last.
const VALUES: [&str; 10] = [
    "min",
    "max",
    "mean",
    "std",
    "q05",
    "q25",
    "median",
    "q75",
    "q95",
    "histogram",
];

fn without_values(output: &mut Value) {
    let columns = output.get_mut("statistics").and_then(Value::as_array_mut);

    for column in columns.into_iter().flatten().filter_map(Value::as_object_mut) {
        column.retain(|field, _| !VALUES.contains(&field.as_str()));
    }
}
