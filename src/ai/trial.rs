use laravel::ai::{self, Agent};
use laravel::prelude::*;
use laravel::task;

use super::{Provider, problem};

const WORD: &str = "datenstrecke";

/// Seconds for a test. A server that has to load the model first takes a while.
const PATIENCE: i64 = 90;

/// Asks a language model to use a tool, as the assistant does.
#[ai::agent(
    instructions = "You test a connection. Do what you are asked with the tools.",
    tools = [word_say],
    max_steps = 3,
    timeout = PATIENCE.seconds(),
)]
pub struct Trial;

/// Say a word.
#[ai::tool]
#[expect(clippy::unused_async, reason = "every tool is asynchronous")]
async fn word_say(word: String) -> laravel::Result<String> {
    tracing::debug!(length = word.len(), "a language model has used a tool");

    Ok("Done".to_owned())
}

impl Trial {
    /// What is wrong with a language model, or nothing.
    pub async fn run(self, provider: &Provider) -> String {
        let prompt = self.prompt(format!("Say the word {WORD} with word_say."));
        // As a stream, because the assistant needs one...
        let answer = provider.answers(prompt).stream().finish();
        let answer = match task::timeout(PATIENCE.seconds(), answer).await {
            Ok(Ok(answer)) => answer,
            Ok(Err(error)) => return problem::told(&error, &provider.secrets()),
            Err(_) => return format!("No answer within {PATIENCE} seconds"),
        };
        let mut calls = answer.steps.iter().flat_map(|step| &step.tool_calls);

        if calls.any(|call| call.arguments["word"] == WORD) {
            String::new()
        } else {
            "The model answers, but it does not use tools. The assistant needs a model that does".to_owned()
        }
    }
}
