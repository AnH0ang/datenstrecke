//! Questions about the rows of a dataset, or of a query over all datasets.
//!
//! They are about what the environment holds now, as its statistics are, and read all of it. A dataset without a
//! snapshot is read in place or computed.

mod axis;
mod chart;
mod condition;
mod profile;
mod relations;
mod rows;
mod statement;

use polars::prelude::*;
use serde::{Deserialize, Serialize};
use serde_json::Value;

pub use axis::Every;
pub use chart::Chart;
pub use condition::Condition;
pub use profile::Profile;
pub use relations::Relations;
pub use rows::Rows;

use crate::flow::Holds;
use crate::learning::features::is_number;
use crate::workspace::Workspace;
use crate::{Refusal, types};

/// The rows that a question is about.
#[derive(Clone, Debug, Default, PartialEq, Eq, Serialize, Deserialize)]
#[serde(default)]
pub struct About {
    pub node: String,
    /// A `SELECT` over the datasets, in the place of one dataset.
    pub query: String,
    pub filters: Vec<Condition>,
}

#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
#[serde(tag = "type", rename_all = "snake_case")]
pub enum Question {
    Chart(Chart),
    Relations(Relations),
    Rows(Rows),
    Profile(Profile),
}

#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct Exploration {
    #[serde(flatten)]
    pub about: About,
    #[serde(flatten)]
    pub question: Question,
}

/// What came out: something to show, and rows for a question that asks for rows.
pub struct Found {
    pub answer: Value,
    pub rows: Option<DataFrame>,
}

impl Found {
    fn of(answer: &impl Serialize) -> Result<Self, Refusal> {
        let answer = serde_json::to_value(answer).map_err(|error| Refusal::new(error.to_string()))?;

        Ok(Self { answer, rows: None })
    }
}

impl Exploration {
    /// The datasets that it reads, for the audit log.
    pub fn datasets(&self, workspace: &Workspace) -> Vec<String> {
        if self.about.query.is_empty() {
            vec![self.about.node.clone()]
        } else {
            statement::tables_named(workspace, &self.about.query)
        }
    }

    pub fn explore(&self, workspace: &Workspace) -> Result<Found, Refusal> {
        let frame = self.about.frame(workspace)?;

        match &self.question {
            Question::Chart(chart) => chart.explore(frame),
            Question::Relations(relations) => relations.explore(frame),
            Question::Rows(rows) => rows.explore(frame),
            Question::Profile(profile) => profile.explore(frame),
        }
    }
}

impl About {
    fn frame(&self, workspace: &Workspace) -> Result<LazyFrame, Refusal> {
        let workspace = workspace.under(workspace.current.clone());
        let mut frame = if self.query.is_empty() {
            self.table(&workspace)?
        } else {
            statement::run(&workspace, &self.query)?
        };

        for condition in &self.filters {
            frame = condition.apply(frame)?;
        }

        Ok(frame)
    }

    fn table(&self, workspace: &Workspace) -> Result<LazyFrame, Refusal> {
        if !workspace.project.datasets().contains_key(&self.node) {
            return Err(Refusal::new(format!("No dataset {}", self.node)).with_code("unknown_node"));
        }

        match workspace.project.holds(&self.node) {
            Holds::Table => workspace.frame(&self.node),
            kind => Err(Refusal::new(format!(
                "{} is {} and has no rows to show",
                self.node,
                kind.article()
            ))),
        }
    }
}

/// Refuses a column that is not made of numbers. True and false count as 1 and 0.
fn numbers_only(schema: &Schema, column: &str, what: &str) -> Result<(), Refusal> {
    let kind = schema.try_get(column)?;

    if is_number(kind) || *kind == DataType::Boolean {
        return Ok(());
    }

    Err(Refusal::new(format!(
        "{what} needs numbers, and {column} is of the type {}",
        types::name(kind)
    )))
}

/// JSON has no word for what is infinite or no number.
fn finite(value: Expr) -> Expr {
    let value = value.cast(DataType::Float64);

    when(value.clone().is_finite()).then(value).otherwise(lit(NULL))
}
