use serde::Serialize;
use serde_json::{Map, Value};

/// A piece of an answer in the stream protocol of the AI SDK, which the Studio reads.
///
/// `Stream::vercel` of the framework writes the same protocol, but three things of it do not fit. It gives every
/// request a new message, while the Studio goes on with the last one after it has run a tool. It says "An error
/// occurred" for every error. And it has no parts of our own, such as `data-conversation-saved`.
#[derive(Clone, Debug, PartialEq, Serialize)]
#[serde(tag = "type", rename_all = "kebab-case", rename_all_fields = "camelCase")]
pub enum Chunk {
    /// Without an id, the last message goes on.
    Start {
        #[serde(skip_serializing_if = "Option::is_none")]
        message_id: Option<String>,
    },
    /// The server has the question, so the Studio does not need to send it again.
    DataConversationSaved {
        data: Value,
        transient: bool,
    },
    StartStep,
    TextStart {
        id: String,
    },
    TextDelta {
        id: String,
        delta: String,
    },
    TextEnd {
        id: String,
    },
    ReasoningStart {
        id: String,
    },
    ReasoningDelta {
        id: String,
        delta: String,
    },
    ReasoningEnd {
        id: String,
    },
    ToolInputStart {
        tool_call_id: String,
        tool_name: String,
    },
    ToolInputDelta {
        tool_call_id: String,
        input_text_delta: String,
    },
    /// The Studio runs a tool of its own as soon as it reads this.
    ToolInputAvailable {
        tool_call_id: String,
        tool_name: String,
        input: Value,
    },
    ToolInputError {
        tool_call_id: String,
        tool_name: String,
        input: Value,
        error_text: String,
    },
    ToolOutputAvailable {
        tool_call_id: String,
        output: Value,
    },
    ToolOutputError {
        tool_call_id: String,
        error_text: String,
    },
    Error {
        error_text: String,
    },
    FinishStep,
    Finish,
}

impl Chunk {
    pub fn saved() -> Self {
        Self::DataConversationSaved {
            data: Value::Object(Map::default()),
            transient: true,
        }
    }
}
