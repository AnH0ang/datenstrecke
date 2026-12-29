//! The Python of a project, as far as the engine meets it. Its source is only read here, and never imported. What has
//! to run goes to a process of the project's own, through [`Python`].

mod functions;
mod hash;

use indexmap::IndexMap;
use polars::prelude::LazyFrame;
use serde::Serialize;
use serde_json::Value;

pub use functions::{Hint, INLINE, StepFunction, StepParam, describe, inline, syntax_error};
pub use hash::code_hash;

use crate::Refusal;
use crate::expression::Context;
use crate::transforms::{Frames, Trained};

/// The step functions of a project by their references, such as `steps.features:bin_recency`.
pub type Functions = IndexMap<String, StepFunction>;

/// What Python is asked to do.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum Kind {
    /// Calls a function with tables and models, and gives back its results.
    Step,
    /// Calls it with tables that have no rows, to learn the columns of its results.
    Check,
    /// Looks at the settings of a training before it is started.
    Settings,
    Train,
    Evaluate,
    /// Adds the predictions of a model to a table.
    Score,
    /// Reads from a connection whose driver exists only for Python.
    Read,
    /// Writes to one.
    Write,
    /// Asks one whether its data changed.
    State,
    /// Lists what one holds.
    Browse,
    /// Asks a model about single rows.
    Question,
    /// Writes the training of a model down as a marimo notebook. The model itself is not loaded.
    Notebook,
}

impl Kind {
    /// Whether it trains a model, or loads one.
    pub const fn is_about_models(self) -> bool {
        matches!(
            self,
            Self::Settings | Self::Train | Self::Evaluate | Self::Score | Self::Question
        )
    }
}

/// One thing to do, with everything that it needs.
pub struct Errand<'a> {
    pub kind: Kind,
    /// The definition of the transform, or the question.
    pub settings: Value,
    pub tables: Frames,
    pub models: IndexMap<String, Trained>,
    pub context: &'a Context,
    /// What a logged model says about where it comes from.
    pub tags: IndexMap<String, String>,
}

/// What came of it.
#[derive(Default)]
pub struct Answer {
    pub value: Value,
    pub tables: IndexMap<String, LazyFrame>,
}

/// Something that can run the code of the project.
pub trait Python: Send + Sync {
    fn run(&self, errand: Errand<'_>) -> Result<Answer, Refusal>;

    /// Says that a model comes soon. What it needs takes seconds to import, which can happen while something else is
    /// computed.
    fn expect_model(&self) {}
}

/// For a place where no code of the project may run.
pub struct Absent;

impl Python for Absent {
    fn run(&self, _: Errand<'_>) -> Result<Answer, Refusal> {
        Err(Refusal::new(
            "This needs the Python of the project, which is not available here",
        ))
    }
}
