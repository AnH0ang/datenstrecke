//! The engine of datenstrecke: the flow format, plans, transforms, checks and snapshots.
//!
//! It knows neither HTTP nor a database. The server and the command line both build on it, and Python code reaches it
//! through the REST API of either.

mod blocking;
pub mod check;
pub mod checks;
pub mod connections;
pub mod document;
pub mod explore;
pub mod export;
pub mod expression;
pub mod flow;
pub mod flowtest;
pub mod formatting;
pub mod hashing;
pub mod learning;
pub mod local;
mod names;
pub mod numbers;
pub mod ops;
pub mod plan;
pub mod preview;
pub mod profile;
pub mod project;
pub mod python;
pub mod questions;
mod random;
mod refusal;
pub mod run;
pub mod sample;
pub mod schema;
pub mod shape;
pub mod sql;
pub mod storage;
pub mod store;
pub mod templates;
pub mod trace;
pub mod transforms;
pub mod types;
pub mod verify;
pub mod workspace;

pub use refusal::Refusal;

/// Sends the warnings of Polars to the log. Otherwise it writes them to the error output, where they mix with answers.
pub fn warnings_quiet() {
    polars::error::set_warning_function(|message, _| tracing::debug!("{message}"));
}
