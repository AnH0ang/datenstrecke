//! The messages of a conversation. In JSON they look as the AI SDK of the Studio knows them.

use laravel::ai::ReplayBlock;
use serde::{Deserialize, Deserializer, Serialize, Serializer};
use serde_json::Value;

/// One question, or one answer with all of its steps.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct ChatMessage {
    pub id: String,
    pub role: Speaker,
    pub parts: Vec<ChatPart>,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum Speaker {
    User,
    Assistant,
}

#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
#[serde(tag = "type", rename_all = "kebab-case")]
pub enum ChatPart {
    /// Everything up to the next one came from one request to the language model.
    StepStart {
        #[serde(default, skip_serializing_if = "Option::is_none")]
        replay: Option<Replay>,
    },
    Text {
        text: String,
    },
    Reasoning {
        text: String,
    },
    #[serde(untagged)]
    Tool(ToolPart),
}

/// What a provider wants to have back word for word, such as signed thoughts. The Studio never gets to see it.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct Replay {
    /// The setup that it was written with. A provider refuses the thoughts of another one.
    pub setup: String,
    pub blocks: Vec<ReplayBlock>,
}

/// A tool that the model has used, and how it went.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct ToolPart {
    #[serde(rename = "type", serialize_with = "with_prefix", deserialize_with = "without_prefix")]
    pub name: String,
    pub tool_call_id: String,
    #[serde(default)]
    pub input: Value,
    #[serde(flatten)]
    pub state: ToolState,
}

#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
#[serde(tag = "state", rename_all = "kebab-case", rename_all_fields = "camelCase")]
pub enum ToolState {
    /// Nobody has run it yet.
    InputAvailable,
    OutputAvailable {
        output: Value,
    },
    OutputError {
        error_text: String,
    },
}

const PREFIX: &str = "tool-";

fn with_prefix<S: Serializer>(name: &str, serializer: S) -> Result<S::Ok, S::Error> {
    serializer.serialize_str(&format!("{PREFIX}{name}"))
}

fn without_prefix<'de, D: Deserializer<'de>>(deserializer: D) -> Result<String, D::Error> {
    let kind = String::deserialize(deserializer)?;

    kind.strip_prefix(PREFIX)
        .map(str::to_owned)
        .ok_or_else(|| serde::de::Error::custom("not a tool"))
}

#[cfg(test)]
mod tests {
    use serde_json::json;

    use super::*;

    #[test]
    fn the_parts_look_as_the_studio_knows_them() {
        let written = json!([
            { "type": "step-start" },
            { "type": "text", "text": "Let me look" },
            { "type": "tool-flow_get", "toolCallId": "c1", "input": {}, "state": "output-available", "output": "x" },
            { "type": "tool-flow_get", "toolCallId": "c2", "input": {}, "state": "output-error", "errorText": "No" },
        ]);
        let parts: Vec<ChatPart> = serde_json::from_value(written.clone()).unwrap();

        assert!(matches!(&parts[2], ChatPart::Tool(tool) if tool.name == "flow_get"));
        assert_eq!(serde_json::to_value(parts).unwrap(), written);
    }
}
