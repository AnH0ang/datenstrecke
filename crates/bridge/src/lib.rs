//! How the Python of a project works for the engine.
//!
//! The engine never loads Python. It starts a process with the interpreter of the project, which asks for something to
//! do over HTTP, fetches the rows that it needs, and sends back rows and an answer. Each process does one thing, so
//! nothing of one step, commit or environment is left when the next one comes. The imports take longer than most
//! steps, so a process that has done them already waits for its turn.

mod api;
mod errand;
mod host;
mod worker;

pub use host::{Host, Options, Tracking};
