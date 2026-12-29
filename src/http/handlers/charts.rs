use datenstrecke_engine::explore::{About, Chart, Exploration, Question as Asked};
use laravel::prelude::*;
use laravel::validation::invalid;
use serde_json::json;

use super::queries::datasets;
use super::rows::{Filter, conditions};
use crate::http::middleware::{Environment, Subject};
use crate::models::Project;
use crate::services::engine::{self, Question};

#[laravel::input]
#[validate(authenticated)]
pub struct ChartOf {
    /// A dataset.
    #[serde(default)]
    node: String,
    /// One `SELECT`, in the place of a dataset.
    #[serde(default)]
    query: String,
    #[serde(default)]
    filters: Vec<Filter>,
    #[validate(one_of(["bar", "line", "histogram", "scatter", "box"]))]
    kind: String,
    /// The column on the axis.
    #[validate(required)]
    x: String,
    /// What is measured.
    #[serde(default)]
    y: String,
    #[validate(one_of(["count", "sum", "mean", "median", "min", "max", "distinct"]))]
    measure: Option<String>,
    /// A column with a color for each value.
    #[serde(default)]
    color: String,
    /// For a time: how long each place on the axis is.
    #[validate(one_of(["auto", "hour", "day", "week", "month", "quarter", "year"]))]
    every: Option<String>,
    /// For numbers: about how many places.
    #[serde(default = "twenty")]
    #[validate(between(2, 200))]
    bins: usize,
    /// For text: how many values.
    #[serde(default = "twenty")]
    #[validate(between(1, 100))]
    limit: usize,
}

fn twenty() -> usize {
    20
}

/// The numbers behind a chart of a dataset, or of a query over the datasets.
pub async fn store(
    project: Project,
    Environment(environment): Environment,
    Valid(input): Valid<ChartOf>,
) -> laravel::Result<Response> {
    if input.node.is_empty() == input.query.is_empty() {
        invalid!(node => "Give either node or query");
    }

    let chart: Chart = serde_json::from_value(json!({
        "kind": input.kind,
        "x": input.x,
        "y": input.y,
        "measure": input.measure.as_deref().unwrap_or("count"),
        "color": input.color,
        "every": input.every.as_deref().unwrap_or("auto"),
        "bins": input.bins,
        "limit": input.limit,
    }))?;
    let about = About {
        node: input.node,
        query: input.query,
        filters: conditions(input.filters)?,
    };
    let situation = project.situation(&environment).await?;
    let question = Question::Explore(Exploration {
        about,
        question: Asked::Chart(chart),
    });
    let mut answer = engine::answer(situation, question).await?;
    let subject = Subject(datasets(&answer));

    if let Some(entries) = answer.value.as_object_mut() {
        entries.remove("datasets");
    }

    let mut response = Json(answer.value).into_response();
    response.extensions_mut().insert(subject);

    Ok(response)
}
