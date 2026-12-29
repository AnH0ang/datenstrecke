//! What the assistant can do, one file per tool.
//!
//! Only `schema_get` runs on the server. The Studio runs the others in `resources/js/widgets/assistant`, because the
//! flow that somebody edits is in their browser until they save it. So a tool can do what that person can do, the API
//! checks their scopes each time, and nothing is written before they press Save.
//!
//! Left out on purpose, as in the MCP server: approvals, members, tokens and secrets. Building, saving and publishing
//! are for the person as well.

mod connection_browse;
mod connection_list;
mod dataset_get;
mod flow_get;
mod node_rename;
mod nodes_delete;
mod nodes_set;
mod preview_create;
pub mod schema_get;

use laravel::ai::Tool;
use serde_json::Value;

use crate::access::Scope;

/// A tool that the Studio runs. The description and the parameters are all that a model knows about it.
pub struct StudioTool {
    pub name: &'static str,
    pub description: &'static str,
    /// The parameters as JSON Schema.
    pub parameters: fn() -> Value,
    /// What somebody needs for what the tool asks the API. Without it, the tool is not offered.
    pub scope: Scope,
    /// Whether it edits the flow. Such a tool is not offered while the person only asks.
    pub changes: bool,
    pub rows: Rows,
}

/// Whether the answer of a tool holds rows or single values, which not every model may see.
pub enum Rows {
    None,
    /// The answer is nothing else, so the tool is only offered to a model that may see them.
    All,
    /// This takes them out of an answer.
    Some(fn(&mut Value)),
}

pub const ALL: [StudioTool; 8] = [
    flow_get::TOOL,
    nodes_set::TOOL,
    nodes_delete::TOOL,
    node_rename::TOOL,
    dataset_get::TOOL,
    preview_create::TOOL,
    connection_list::TOOL,
    connection_browse::TOOL,
];

impl StudioTool {
    pub fn offer<A>(&self) -> Tool<A> {
        Tool::client(self.name, self.description, (self.parameters)())
    }
}

const HIDDEN: &str = "Left out, because the language model that is used now may not see rows";

/// The answer of a tool without the rows in it.
///
/// A conversation can go on with another model than the one that was allowed to see them.
pub fn without_rows(tool: &str, mut output: Value) -> Value {
    match ALL.iter().find(|known| known.name == tool).map(|known| &known.rows) {
        Some(Rows::All) => HIDDEN.into(),
        Some(Rows::Some(take_out)) => {
            take_out(&mut output);
            output
        }
        _ => output,
    }
}

#[cfg(test)]
mod tests {
    use std::collections::BTreeSet;

    use regex::Regex;
    use serde_json::json;

    use super::*;

    /// The Studio reads the fields of each tool with a schema of its own.
    #[test]
    fn the_studio_runs_every_tool_with_its_fields() {
        let studio = include_str!("../../../resources/js/widgets/assistant/model/tools.ts");
        let field = Regex::new(r"(\w+): z\.").unwrap();

        for tool in &ALL {
            let start = format!("\n  {}: tool({{\n", tool.name);
            let (_, rest) = studio
                .split_once(&start)
                .unwrap_or_else(|| panic!("{} is missing in tools.ts", tool.name));
            let input = rest
                .lines()
                .find(|line| line.trim_start().starts_with("input:"))
                .unwrap();
            let shape = match input.trim().trim_end_matches(',').strip_prefix("input: ").unwrap() {
                inline if inline.starts_with("z.") => inline.to_owned(),
                named => studio
                    .lines()
                    .find(|line| line.starts_with(&format!("const {named} = ")))
                    .unwrap()
                    .to_owned(),
            };
            let fields: BTreeSet<_> = field
                .captures_iter(shape.split_once("z.object(").unwrap().1)
                .map(|found| found[1].to_owned())
                .collect();
            let parameters = (tool.parameters)();
            let known: BTreeSet<_> = parameters["properties"].as_object().unwrap().keys().cloned().collect();

            assert_eq!(fields, known, "{}", tool.name);
        }
    }

    #[test]
    fn rows_are_taken_out_of_what_a_tool_has_answered() {
        let dataset = json!({
            "name": "orders",
            "statistics": [{ "name": "amount", "nulls": 1, "min": 3, "max": 90_000, "median": 12 }],
        });

        assert_eq!(
            without_rows("dataset_get", dataset),
            json!({ "name": "orders", "statistics": [{ "name": "amount", "nulls": 1 }] })
        );
        assert_eq!(without_rows("preview_create", json!({ "rows": [["Ada"]] })), HIDDEN);
        assert_eq!(without_rows("flow_get", json!("flows")), "flows");
    }
}
