use laravel::ai::{self, Agent, Tools};
use laravel::prelude::*;
use serde_json::json;
use sha2::{Digest, Sha256};

use super::Provider;
use super::instructions::instructions;
use super::tools::schema_get::schema_get;
use super::tools::{ALL, Rows, StudioTool};
use crate::access::{Grants, Scope};
use crate::models::LanguageModel;

/// The assistant as one person has it for one question: with the tools that they and the language model may use.
pub struct Assistant {
    editing: bool,
    sees_rows: bool,
    offered: Vec<&'static StudioTool>,
}

impl Assistant {
    pub fn new(grants: &Grants, project: &str, language_model: &LanguageModel, editing: bool) -> Self {
        let editing = editing && grants.allow(Scope::FlowWrite, project, "");
        let sees_rows = language_model.sees_rows && grants.allow(Scope::DatasetPreview, project, "");
        let offered = ALL
            .iter()
            .filter(|tool| editing || !tool.changes)
            .filter(|tool| sees_rows || !matches!(tool.rows, Rows::All))
            .filter(|tool| grants.allow(tool.scope, project, ""))
            .collect();

        Self {
            editing,
            sees_rows,
            offered,
        }
    }

    pub fn sees_rows(&self) -> bool {
        self.sees_rows
    }

    /// Changes with everything that a model is told before a conversation, and with the model itself.
    pub fn setup(&self, provider: &Provider) -> String {
        let told = json!([provider.name(), self.instructions(), self.tools().definitions()]);

        format!("{:x}", Sha256::digest(told.to_string()))
    }

    /// The names of all tools that it has.
    pub fn tool_names(&self) -> Vec<String> {
        self.tools()
            .as_slice()
            .iter()
            .map(|tool| tool.name().to_owned())
            .collect()
    }
}

/// An answer that calls a tool of the Studio ends there. The Studio runs the tool, and asks again with the result.
///
/// The Studio counts the steps of an answer. The limits here are for a model that would never come to an end.
#[ai::agent(
    max_steps = 25,
    timeout = 10.minutes(),
    repair_unknown_tools,
    cache_instructions,
    cache_tool_definitions
)]
impl Agent for Assistant {
    fn instructions(&self) -> String {
        instructions(self.editing, self.sees_rows)
    }

    fn tools(&self) -> Tools<Self> {
        self.offered
            .iter()
            .fold(ai::tools![schema_get], |tools, tool| tools.with(tool.offer()))
    }
}
