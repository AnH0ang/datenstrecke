use laravel::ai::{Event, FinishReason, Step, ToolCall, ToolOutput, ToolResult};
use serde_json::Value;

use super::chunk::Chunk;
use crate::models::{ChatPart, Replay, ToolPart, ToolState};

/// Writes down an answer while it comes in, and says what the Studio has to know of it.
pub struct Transcript {
    /// The tools that the model has. The Studio would run others too, if it heard of a call.
    offered: Vec<String>,
    /// See [`Replay::setup`].
    setup: String,
    pub parts: Vec<ChatPart>,
}

impl Transcript {
    pub fn new(offered: Vec<String>, setup: String) -> Self {
        Self {
            offered,
            setup,
            parts: Vec::new(),
        }
    }

    pub fn record(&mut self, event: Event) -> Vec<Chunk> {
        match event {
            Event::StepStart { .. } => {
                self.parts.push(ChatPart::StepStart { replay: None });
                vec![Chunk::StartStep]
            }
            Event::TextStart { id } => {
                self.parts.push(ChatPart::Text { text: String::new() });
                vec![Chunk::TextStart { id }]
            }
            Event::TextDelta { id, delta } => {
                if let Some(ChatPart::Text { text }) = self.parts.last_mut() {
                    text.push_str(&delta);
                }
                vec![Chunk::TextDelta { id, delta }]
            }
            Event::TextEnd { id } => vec![Chunk::TextEnd { id }],
            Event::ReasoningStart { id } => {
                self.parts.push(ChatPart::Reasoning { text: String::new() });
                vec![Chunk::ReasoningStart { id }]
            }
            Event::ReasoningDelta { id, delta } => {
                if let Some(ChatPart::Reasoning { text }) = self.parts.last_mut() {
                    text.push_str(&delta);
                }
                vec![Chunk::ReasoningDelta { id, delta }]
            }
            Event::ReasoningEnd { id } => vec![Chunk::ReasoningEnd { id }],
            Event::ToolInputStart { id, tool_name } => vec![Chunk::ToolInputStart {
                tool_call_id: id,
                tool_name,
            }],
            Event::ToolInputDelta { id, delta } => vec![Chunk::ToolInputDelta {
                tool_call_id: id,
                input_text_delta: delta,
            }],
            Event::ToolCall(call) => self.called(call),
            Event::ToolInputError {
                id,
                tool_name,
                input,
                error,
            } => self.refused(id, tool_name, input.into(), error),
            Event::ToolResult {
                result,
                preliminary: false,
            } => self.settled(result),
            Event::StepFinish(step) => self.finished(step),
            // Nothing that this assistant uses...
            Event::StreamStart { .. }
            | Event::ToolResult { .. }
            | Event::ToolApprovalRequest { .. }
            | Event::ProviderTool { .. }
            | Event::Citation(_)
            | Event::Finished(_) => Vec::new(),
        }
    }

    fn called(&mut self, call: ToolCall) -> Vec<Chunk> {
        if !self.offered.contains(&call.name) {
            let error = format!("There is no tool {}", call.name);
            return self.refused(call.id, call.name, call.arguments, error);
        }

        self.parts.push(ChatPart::Tool(ToolPart {
            name: call.name.clone(),
            tool_call_id: call.id.clone(),
            input: call.arguments.clone(),
            state: ToolState::InputAvailable,
        }));

        vec![Chunk::ToolInputAvailable {
            tool_call_id: call.id,
            tool_name: call.name,
            input: call.arguments,
        }]
    }

    fn refused(&mut self, id: String, name: String, input: Value, error: String) -> Vec<Chunk> {
        self.parts.push(ChatPart::Tool(ToolPart {
            name: name.clone(),
            tool_call_id: id.clone(),
            input: input.clone(),
            state: ToolState::OutputError {
                error_text: error.clone(),
            },
        }));

        vec![Chunk::ToolInputError {
            tool_call_id: id,
            tool_name: name,
            input,
            error_text: error,
        }]
    }

    /// The result of a tool that ran on the server.
    fn settled(&mut self, result: ToolResult) -> Vec<Chunk> {
        let state = if result.is_ok() {
            ToolState::OutputAvailable {
                output: match result.output {
                    ToolOutput::Json(value) => value,
                    other => other.as_text().into(),
                },
            }
        } else {
            ToolState::OutputError {
                error_text: result.output.as_text(),
            }
        };
        let known = self.parts.iter_mut().rev().find_map(|part| match part {
            ChatPart::Tool(tool) if tool.tool_call_id == result.id => Some(tool),
            _ => None,
        });

        if let Some(tool) = known {
            tool.state = state.clone();
        }

        match state {
            ToolState::OutputAvailable { output } => vec![Chunk::ToolOutputAvailable {
                tool_call_id: result.id,
                output,
            }],
            ToolState::OutputError { error_text } => vec![Chunk::ToolOutputError {
                tool_call_id: result.id,
                error_text,
            }],
            ToolState::InputAvailable => Vec::new(),
        }
    }

    fn finished(&mut self, step: Step) -> Vec<Chunk> {
        let start = self.parts.iter_mut().rev().find_map(|part| match part {
            ChatPart::StepStart { replay } => Some(replay),
            _ => None,
        });

        if let Some(replay) = start.filter(|_| !step.replay_blocks.is_empty()) {
            *replay = Some(Replay {
                setup: self.setup.clone(),
                blocks: step.replay_blocks,
            });
        }

        match step.finish_reason {
            FinishReason::ContentFilter => vec![Chunk::Error {
                error_text: "The language model refuses to answer this".to_owned(),
            }],
            _ => vec![Chunk::FinishStep],
        }
    }
}

#[cfg(test)]
mod tests {
    use serde_json::json;

    use super::*;

    fn call(name: &str) -> Event {
        Event::ToolCall(ToolCall {
            id: "c1".to_owned(),
            name: name.to_owned(),
            arguments: json!({ "yaml": "" }),
            result_id: None,
        })
    }

    #[test]
    fn the_studio_never_hears_of_a_tool_that_was_not_offered() {
        let mut transcript = Transcript::new(vec!["flow_get".to_owned()], String::new());

        assert!(matches!(
            &transcript.record(call("flow_get"))[..],
            [Chunk::ToolInputAvailable { .. }]
        ));
        assert!(matches!(
            &transcript.record(call("nodes_set"))[..],
            [Chunk::ToolInputError { .. }]
        ));
        assert!(matches!(
            &transcript.parts[1],
            ChatPart::Tool(ToolPart {
                state: ToolState::OutputError { .. },
                ..
            })
        ));
    }

    #[test]
    fn the_chunks_look_as_the_ai_sdk_reads_them() {
        let mut transcript = Transcript::new(vec!["flow_get".to_owned()], String::new());
        let chunk = transcript.record(call("flow_get")).remove(0);

        assert_eq!(
            json!(chunk),
            json!({ "type": "tool-input-available", "toolCallId": "c1", "toolName": "flow_get", "input": { "yaml": "" } })
        );
        assert_eq!(
            json!(Chunk::saved()),
            json!({ "type": "data-conversation-saved", "data": {}, "transient": true })
        );
    }
}
