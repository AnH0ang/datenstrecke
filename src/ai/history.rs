//! The messages of a conversation as a language model gets them.

use laravel::ai::{Message, ReplayBlock, ToolCall, ToolOutput, ToolResult};
use serde_json::{Value, json};

use super::tools::without_rows;
use crate::models::{ChatMessage, ChatPart, Speaker, ToolPart, ToolState};

/// The name under which the framework knows the provider that signs its thoughts.
const SIGNS: &str = "anthropic";

/// What happened in one request to the language model.
#[derive(Default)]
struct Step {
    text: String,
    tools: Vec<ToolPart>,
    setup: String,
    blocks: Vec<ReplayBlock>,
}

/// All messages, with the thoughts that were written with the same setup, and without rows if the model may not see
/// them.
pub fn history(messages: Vec<ChatMessage>, setup: &str, sees_rows: bool) -> Vec<Message> {
    let mut found = Vec::new();

    for message in messages {
        match message.role {
            Speaker::User => found.push((String::new(), Message::user(words(&message)))),
            Speaker::Assistant => {
                for step in steps(message.parts) {
                    found.extend(told(step, sees_rows));
                }
            }
        }
    }

    // Thoughts only count together with all that came before them. So the ones before a change of the setup stay out...
    let changed = found
        .iter()
        .rposition(|(written, message)| !message.replay_blocks.is_empty() && written != setup);

    for (_, message) in found.iter_mut().take(changed.map_or(0, |place| place + 1)) {
        message.replay_blocks.clear();
    }

    found.into_iter().map(|(_, message)| message).collect()
}

fn words(message: &ChatMessage) -> String {
    let words = message.parts.iter().filter_map(|part| match part {
        ChatPart::Text { text } => Some(text.as_str()),
        _ => None,
    });

    words.collect::<Vec<_>>().join("\n\n")
}

fn steps(parts: Vec<ChatPart>) -> Vec<Step> {
    let mut steps = vec![Step::default()];

    for part in parts {
        if let ChatPart::StepStart { replay } = part {
            let (setup, blocks) = replay.map_or_default(|replay| (replay.setup, replay.blocks));
            steps.push(Step {
                setup,
                blocks,
                ..Step::default()
            });
        } else if let Some(step) = steps.last_mut() {
            match part {
                ChatPart::Text { text } => step.text.push_str(&text),
                ChatPart::Tool(tool) => step.tools.push(tool),
                ChatPart::Reasoning { .. } | ChatPart::StepStart { .. } => {}
            }
        }
    }

    steps
}

/// A step as the message of the model, and one with the results of its tools. Each with the setup of its thoughts.
fn told(step: Step, sees_rows: bool) -> Vec<(String, Message)> {
    if step.text.is_empty() && step.tools.is_empty() {
        return Vec::new();
    }

    let calls = step.tools.iter().map(call).collect();
    let answer = Message::assistant_step(step.text, String::new(), calls, step.blocks, Some(SIGNS.to_owned()));
    let mut found = vec![(step.setup, answer)];

    if !step.tools.is_empty() {
        let results = step.tools.into_iter().map(|tool| result(tool, sees_rows)).collect();
        found.push((String::new(), Message::tool_results(results)));
    }

    found
}

fn call(tool: &ToolPart) -> ToolCall {
    ToolCall {
        id: tool.tool_call_id.clone(),
        name: tool.name.clone(),
        // Providers take nothing else, and a call that was cut off holds a piece of text...
        arguments: if tool.input.is_object() {
            tool.input.clone()
        } else {
            json!({})
        },
        result_id: None,
    }
}

/// Every call needs a result, or else a provider refuses all that comes after it.
fn result(tool: ToolPart, sees_rows: bool) -> ToolResult {
    let ToolCall {
        id, name, arguments, ..
    } = call(&tool);
    let (output, failed) = match tool.state {
        ToolState::OutputAvailable { output } if sees_rows => (output, false),
        ToolState::OutputAvailable { output } => (without_rows(&name, output), false),
        ToolState::OutputError { error_text } => (error_text.into(), true),
        ToolState::InputAvailable => ("The person stopped this".into(), true),
    };

    ToolResult {
        id,
        name,
        arguments,
        output: match output {
            Value::String(text) => ToolOutput::Text(text),
            other => ToolOutput::Json(other),
        },
        result_id: None,
        failed,
        denied: false,
    }
}

#[cfg(test)]
mod tests {
    use laravel::ai::Role;

    use super::*;

    fn conversation(messages: &Value) -> Vec<ChatMessage> {
        serde_json::from_value(messages.clone()).unwrap()
    }

    fn thinking(setup: &str) -> Value {
        json!({ "type": "step-start", "replay": { "setup": setup, "blocks": [{ "data": { "type": "thinking" } }] } })
    }

    #[test]
    fn a_step_is_followed_by_the_results_of_its_tools() {
        let messages = conversation(&json!([
            { "id": "m1", "role": "user", "parts": [
                { "type": "text", "text": "<studio>\n</studio>" },
                { "type": "text", "text": "Add a filter" },
            ] },
            { "id": "a1", "role": "assistant", "parts": [
                { "type": "step-start" },
                { "type": "reasoning", "text": "Hm" },
                { "type": "tool-flow_get", "toolCallId": "c1", "input": {}, "state": "output-available", "output": "x" },
                { "type": "tool-flow_get", "toolCallId": "c2", "input": {}, "state": "input-available" },
                { "type": "step-start" },
                { "type": "text", "text": "Done" },
            ] },
            { "id": "a2", "role": "assistant", "parts": [] },
        ]));
        let told = history(messages, "", true);
        let roles: Vec<_> = told.iter().map(|message| message.role).collect();

        assert_eq!(roles, [Role::User, Role::Assistant, Role::Tool, Role::Assistant]);
        assert_eq!(told[0].text(), "<studio>\n</studio>\n\nAdd a filter");
        let results: Vec<_> = told[2].tool_results_iter().collect();
        assert_eq!((results[0].output.as_text().as_str(), results[0].failed), ("x", false));
        assert_eq!(
            (results[1].output.as_text().as_str(), results[1].failed),
            ("The person stopped this", true)
        );
    }

    #[test]
    fn rows_do_not_reach_a_model_that_may_not_see_them() {
        let messages = conversation(&json!([
            { "id": "a1", "role": "assistant", "parts": [
                { "type": "tool-preview_create", "toolCallId": "c1", "input": { "node": "orders" },
                  "state": "output-available", "output": { "rows": [["Ada"]] } },
            ] },
        ]));
        let output = |sees_rows| {
            let told = history(messages.clone(), "", sees_rows);
            told[1].tool_results_iter().next().unwrap().output.as_text()
        };

        assert!(output(true).contains("Ada"));
        assert!(!output(false).contains("Ada"));
    }

    #[test]
    fn thoughts_only_go_back_to_the_setup_that_they_came_from() {
        let text = json!({ "type": "text", "text": "Hello" });
        let messages = conversation(&json!([
            { "id": "a1", "role": "assistant", "parts": [thinking("one"), text] },
            { "id": "a2", "role": "assistant", "parts": [thinking("two"), text] },
            { "id": "a3", "role": "assistant", "parts": [thinking("one"), text] },
        ]));
        let kept = |setup| {
            let told = history(messages.clone(), setup, true);
            told.iter()
                .map(|message| message.replay_blocks.len())
                .collect::<Vec<_>>()
        };

        assert_eq!(kept("one"), [0, 0, 1]);
        assert_eq!(kept("two"), [0, 0, 0]);
    }
}
