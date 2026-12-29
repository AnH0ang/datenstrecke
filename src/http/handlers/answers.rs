use laravel::container::Inject;
use laravel::http::sse::EventStream;
use laravel::prelude::*;
use laravel::str::Uuid;
use laravel::task;
use serde_json::Value;

use crate::actions::assistant::ask;
use crate::ai::{Answer, Assistant, Provider, Seats, Sent};
use crate::http::middleware::Caller;
use crate::models::Project;

#[laravel::input]
#[validate(authenticated)]
pub struct Asked {
    #[validate(required)]
    language_model: String,
    /// Whether the assistant gets the tools that change the flow.
    editing: bool,
    /// Messages of the AI SDK. The end of the conversation is enough.
    #[validate(min_items(1))]
    messages: Vec<Value>,
}

/// One step of an answer, as a stream for the AI SDK. The first message creates the conversation.
///
/// An answer that calls tools ends there. The Studio runs them, and asks again with the results.
pub async fn store(
    project: Project,
    Params((_, id)): Params<(String, Uuid)>,
    caller: Caller,
    seats: Inject<Seats>,
    Valid(input): Valid<Asked>,
) -> laravel::Result<Response> {
    let model = project.language_model(&input.language_model).await?;
    let provider = Provider::of(&model)?;
    let messages = Sent::read(input.messages)?;
    let seat = seats.take(caller.user.id)?;
    let answer = Answer {
        conversation: id,
        question: ask(&project, &caller.user, id, messages).await?,
        assistant: Assistant::new(&caller.grants, &project.slug, &model, input.editing),
        provider,
        seat,
    };
    tracing::info!(
        project = project.slug,
        model = model.name,
        editing = input.editing,
        "assistant answers"
    );

    // In the background, because an answer is also kept when the browser goes away...
    let stream = EventStream::channel(async move |reader| task::background(answer.write(reader)));

    Ok(stream
        .without_end_event()
        .with_header("x-vercel-ai-ui-message-stream", "v1")
        // A proxy that compresses text would hold pieces back to do so.
        .with_header("cache-control", "no-cache, no-transform")
        .into_response())
}
