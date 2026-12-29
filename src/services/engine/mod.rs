//! The engine inside of the server: which project, which environment, and what is kept between two questions.

mod code;
pub mod environment;
mod logs;
mod projects;
mod python;
mod question;
mod remote;
mod situation;
mod store;

pub use code::{brings_code, is_code, overrides};
pub use environment::ensure;
pub use logs::Logs;
pub use projects::{project, project_with, texts};
pub use python::{Interpreter, surroundings};
pub use question::{Answer, Question, arrow, ask};
pub use remote::{answer, serve};
pub use situation::Situation;
pub use store::{Shelf, discard, store};

use datenstrecke_engine::Refusal;

use crate::support::{Detail, Problem};

/// An error of the engine as an answer of the API. The place in the definition is its subject.
impl From<Refusal> for Problem {
    fn from(refusal: Refusal) -> Self {
        let problem = match refusal.code {
            "storage" | "connection" => Self::unavailable("infrastructure", refusal.message.clone()),
            // The message is about a definition or about data, and both belong to whoever asks.
            code => Self::new(code, refusal.message.clone()),
        };

        if refusal.field.is_empty() {
            return problem;
        }

        problem.with_details([Detail::new(refusal.code, refusal.message, refusal.field)])
    }
}
