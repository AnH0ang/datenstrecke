use datenstrecke_engine::explore::{About, Exploration, Question as Asked, Rows};
use laravel::prelude::*;

use super::previews::{rows, thousand};
use crate::http::middleware::Environment;
use crate::models::Project;
use crate::services::engine::{self, Answer, Question};

#[laravel::input]
#[validate(authenticated)]
pub struct Statement {
    /// One `SELECT`. A dataset is a table with its name.
    #[validate(required)]
    query: String,
    #[serde(default = "thousand")]
    #[validate(between(1, 10_000))]
    rows: u32,
}

/// The first rows of a Polars SQL query over the datasets of a project, as an Arrow stream.
///
/// The header `X-Preview` holds the number of all its rows. A query reads datasets only, and changes nothing.
pub async fn store(
    project: Project,
    Environment(environment): Environment,
    Valid(statement): Valid<Statement>,
) -> laravel::Result<Response> {
    let question = Asked::Rows(Rows {
        rows: statement.rows,
        ..Rows::default()
    });
    let about = About {
        query: statement.query,
        ..About::default()
    };
    let situation = project.situation(&environment).await?;
    let answer = engine::answer(situation, Question::Explore(Exploration { about, question })).await?;
    let read = datasets(&answer);

    Ok(rows(answer, read))
}

/// What somebody has seen, for the audit log.
pub(super) fn datasets(answer: &Answer) -> String {
    let named = answer.value["datasets"]
        .as_array()
        .into_iter()
        .flatten()
        .filter_map(|name| name.as_str());

    named.collect::<Vec<_>>().join(", ")
}
