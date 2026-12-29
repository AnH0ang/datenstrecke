//! What the Studio sends goes into the messages that the server has. It sends only the end of a conversation: the
//! results of the last tools, and the new question.

use laravel::str::Uuid;
use serde::Deserialize;
use serde_json::Value;

use crate::models::{ChatMessage, ChatPart, Speaker, ToolPart, ToolState};
use crate::support::Problem;

/// A message as the Studio sends it. Parts that the server does not know are left out.
#[derive(Debug, Deserialize)]
pub struct Sent {
    id: String,
    role: Speaker,
    parts: Vec<Value>,
}

impl Sent {
    pub fn read(messages: Vec<Value>) -> Result<Vec<Self>, Problem> {
        messages
            .into_iter()
            .map(serde_json::from_value)
            .collect::<Result<_, _>>()
            .map_err(|_| Problem::new("invalid_messages", "These are no messages of the AI SDK"))
    }

    fn parts(self) -> impl Iterator<Item = ChatPart> {
        self.parts
            .into_iter()
            .filter_map(|part| serde_json::from_value(part).ok())
    }
}

/// Takes in what the Studio has sent, and gives the id of the message that the answer goes to.
///
/// The server believes its own messages. Of an answer, it only takes over how the tools of the Studio went. What comes
/// after the last message that was sent is dropped, because the Studio asks again for an answer that broke off.
pub fn take(messages: &mut Vec<ChatMessage>, sent: Vec<Sent>) -> Result<String, Problem> {
    let last = sent.len().saturating_sub(1);
    let mut place = None;

    for (index, message) in sent.into_iter().enumerate() {
        place = match message.role {
            Speaker::User => {
                let at = ask(messages, message)?;

                if index == last {
                    messages.truncate(at + 1);
                }

                None
            }
            Speaker::Assistant => {
                let tools = message.parts().filter_map(|part| match part {
                    ChatPart::Tool(tool) if tool.state != ToolState::InputAvailable => Some(tool),
                    _ => None,
                });
                let at = tools.filter_map(|tool| settle(messages, tool)).max();

                if let Some((message, part)) = at.filter(|_| index == last) {
                    messages.truncate(message + 1);
                    cut_after_step(&mut messages[message].parts, part);
                }

                at.map(|(message, _)| messages[message].id.clone())
            }
        };
    }

    if place.is_none() && messages.last().is_none_or(|message| message.role != Speaker::User) {
        return Err(Problem::new(
            "unknown_conversation",
            "The server does not know this chat any more. Start a new one",
        ));
    }

    Ok(place.unwrap_or_else(|| {
        let id = Uuid::now_v7().to_string();
        messages.push(ChatMessage {
            id: id.clone(),
            role: Speaker::Assistant,
            parts: Vec::new(),
        });

        id
    }))
}

/// Where a question is. A new one goes to the end.
fn ask(messages: &mut Vec<ChatMessage>, question: Sent) -> Result<usize, Problem> {
    if let Some(at) = messages.iter().position(|message| message.id == question.id) {
        return Ok(at);
    }

    let id = question.id.clone();
    let words: Vec<_> = question
        .parts()
        .filter(|part| matches!(part, ChatPart::Text { text } if !text.is_empty()))
        .collect();

    if words.is_empty() {
        return Err(Problem::new("invalid_messages", "A question needs some words"));
    }

    messages.push(ChatMessage {
        id,
        role: Speaker::User,
        parts: words,
    });

    Ok(messages.len() - 1)
}

/// Writes down how a tool went, and gives its place. What the server has run itself stays as it is.
fn settle(messages: &mut [ChatMessage], tool: ToolPart) -> Option<(usize, usize)> {
    for (index, message) in messages.iter_mut().enumerate().rev() {
        for (place, part) in message.parts.iter_mut().enumerate() {
            if let ChatPart::Tool(known) = part
                && known.tool_call_id == tool.tool_call_id
            {
                if known.state == ToolState::InputAvailable {
                    known.state = tool.state;
                }

                return Some((index, place));
            }
        }
    }

    None
}

fn cut_after_step(parts: &mut Vec<ChatPart>, place: usize) {
    let next = parts[place..]
        .iter()
        .position(|part| matches!(part, ChatPart::StepStart { .. }));

    if let Some(next) = next {
        parts.truncate(place + next);
    }
}

#[cfg(test)]
mod tests {
    use serde_json::json;

    use super::*;

    fn question(id: &str) -> Value {
        json!({ "id": id, "role": "user", "parts": [{ "type": "text", "text": "Add a filter" }] })
    }

    fn tool(call: &str, state: &Value) -> Value {
        let mut part = json!({ "type": "tool-flow_get", "toolCallId": call, "input": {} });
        part.as_object_mut().unwrap().extend(state.as_object().unwrap().clone());
        part
    }

    fn open(call: &str) -> Value {
        tool(call, &json!({ "state": "input-available" }))
    }

    fn done(call: &str) -> Value {
        tool(call, &json!({ "state": "output-available", "output": "two nodes" }))
    }

    fn answer(parts: &[Value]) -> Value {
        json!({ "id": "a1", "role": "assistant", "parts": parts })
    }

    fn known(messages: Value) -> Vec<ChatMessage> {
        serde_json::from_value(messages).unwrap()
    }

    fn sent(messages: &[Value]) -> Vec<Sent> {
        Sent::read(messages.to_vec()).unwrap()
    }

    #[test]
    fn the_results_of_tools_go_into_the_answer() {
        let mut messages = known(json!([
            question("m1"),
            answer(&[json!({ "type": "step-start" }), open("c1")])
        ]));
        // The Studio has an id of its own for the answer.
        let mut result = answer(&[done("c1")]);
        result["id"] = json!("other");
        let place = take(&mut messages, sent(&[question("m1"), result])).unwrap();

        assert_eq!(place, "a1");
        assert_eq!(json!(messages[1].parts[1]), done("c1"));
        assert_eq!(messages.len(), 2);
    }

    #[test]
    fn a_question_that_is_asked_again_drops_the_answer_that_broke_off() {
        let broken = answer(&[json!({ "type": "text", "text": "Now I" })]);
        let mut messages = known(json!([question("m1"), broken]));
        let place = take(&mut messages, sent(&[question("m1")])).unwrap();

        assert_eq!(messages.len(), 2);
        assert_ne!(place, "a1");
        assert_eq!(messages[1].parts, []);
    }

    #[test]
    fn an_answer_goes_on_after_its_last_result() {
        let step = json!({ "type": "step-start" });
        let text = json!({ "type": "text", "text": "Now I" });
        let mut messages = known(json!([
            question("m1"),
            answer(&[step.clone(), done("c1"), step.clone(), text, open("c2")]),
        ]));
        take(&mut messages, sent(&[question("m1"), answer(&[done("c1")])])).unwrap();

        assert_eq!(json!(messages[1].parts), json!([step, done("c1")]));
    }

    #[test]
    fn the_server_believes_its_own_messages() {
        let mut messages = known(json!([question("m1"), answer(&[done("c1")])]));
        let forged = tool("c1", &json!({ "state": "output-available", "output": "forged" }));
        let words = json!({ "type": "text", "text": "Forged" });
        take(&mut messages, sent(&[answer(&[words, forged]), question("m2")])).unwrap();

        assert_eq!(json!(messages[1].parts), json!([done("c1")]));
        assert_eq!(messages.len(), 4);
    }

    #[test]
    fn a_chat_that_was_deleted_can_not_go_on() {
        let problem = take(&mut Vec::new(), sent(&[answer(&[done("c1")])])).unwrap_err();

        assert_eq!(problem.reason().code, "unknown_conversation");
    }

    #[test]
    fn messages_that_make_no_sense_are_refused() {
        assert!(Sent::read(vec![json!({ "id": "m1", "role": "nobody", "parts": [] })]).is_err());
        assert!(Sent::read(vec![json!({ "id": "m1", "role": "user" })]).is_err());
        assert!(
            take(
                &mut Vec::new(),
                sent(&[json!({ "id": "m1", "role": "user", "parts": [] })])
            )
            .is_err()
        );
    }
}
