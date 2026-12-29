//! The language models of a project, and what people and the assistant say to each other.

mod ask;
mod connect;
mod keep;
mod test;

pub use ask::{Question, ask};
pub use connect::{Given, connect};
pub use keep::keep;
pub use test::test;
