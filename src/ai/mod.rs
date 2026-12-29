//! The assistant: a chat in the Studio that helps with flows. It talks to a language model that the project has
//! connected itself.

mod answer;
mod assistant;
mod chunk;
mod history;
mod instructions;
mod problem;
mod provider;
mod schema;
mod seats;
mod thread;
pub mod tools;
mod transcript;
mod trial;

pub use answer::Answer;
pub use assistant::Assistant;
pub use provider::Provider;
pub use seats::Seats;
pub use thread::{Sent, take};
pub use trial::Trial;
