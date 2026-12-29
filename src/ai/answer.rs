use laravel::ai::{Agent, Event};
use laravel::http::sse::{self, Sender};
use laravel::prelude::*;
use laravel::str::Uuid;
use laravel::stream::StreamExt;
use laravel::task;

use super::chunk::Chunk;
use super::history::history;
use super::seats::Seat;
use super::transcript::Transcript;
use super::{Assistant, Provider, problem};
use crate::actions::assistant::{Question, keep};

/// One answer that a language model is going to write.
pub struct Answer {
    pub conversation: Uuid,
    pub question: Question,
    pub assistant: Assistant,
    pub provider: Provider,
    pub seat: Seat,
}

/// How an answer came to its end.
enum End {
    Done,
    Failed(String),
    /// Nobody reads it any more, because the person has stopped it or closed the page.
    Left,
}

impl Answer {
    /// Sends the answer while the model writes it, and keeps all that was written, however it ends.
    ///
    /// Without a reader, the model stops.
    pub async fn write(self, reader: Sender) -> laravel::Result<()> {
        let Self {
            conversation,
            question,
            assistant,
            provider,
            seat,
        } = self;
        let mut transcript = Transcript::new(assistant.tool_names(), assistant.setup(&provider));
        let messages = history(question.messages, &assistant.setup(&provider), assistant.sees_rows());
        let start = Chunk::Start {
            message_id: question.is_new.then(|| question.answer.clone()),
        };
        let mut events = provider.answers(assistant.with_messages(messages)).stream();
        let mut waiting = vec![start, Chunk::saved()];

        let end = loop {
            if send(&reader, waiting).await.is_err() {
                break End::Left;
            }

            let event = task::select! {
                () = reader.closed() => break End::Left,
                event = events.next() => event,
            };
            waiting = match event {
                Some(Ok(Event::Finished(_))) | None => break End::Done,
                Some(Ok(event)) => transcript.record(event),
                Some(Err(error)) => break End::Failed(problem::told(&error, &provider.secrets())),
            };
        };

        // The next question comes as soon as the stream ends, and needs all of this to be done...
        drop(events);
        drop(seat);
        keep(conversation, &question.answer, transcript.parts).await?;

        let last = match end {
            End::Left => return Ok(()),
            End::Done => Chunk::Finish,
            End::Failed(problem) => {
                tracing::warn!(%conversation, "a language model gave no answer");
                Chunk::Error { error_text: problem }
            }
        };
        send(&reader, vec![last]).await?;
        reader.send(sse::Event::message("[DONE]")).await
    }
}

async fn send(reader: &Sender, chunks: Vec<Chunk>) -> laravel::Result<()> {
    for chunk in chunks {
        reader.send(sse::Event::message(Json(chunk))).await?;
    }

    Ok(())
}
