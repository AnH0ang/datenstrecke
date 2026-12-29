use datenstrecke_engine::explore::{About, Condition, Exploration, Question as Asked, Rows};
use laravel::prelude::*;
use serde_json::json;

use super::previews::{rows, thousand};
use crate::http::middleware::Environment;
use crate::models::Project;
use crate::services::engine::{self, Question};

/// Keeps the rows for which it is true.
#[laravel::input]
pub struct Filter {
    #[validate(required)]
    column: String,
    #[validate(one_of(["eq", "ne", "lt", "le", "gt", "ge", "contains", "starts_with", "null", "not_null"]))]
    op: String,
    /// The type of the column says how it is read.
    #[serde(default)]
    value: String,
}

pub(super) fn conditions(filters: Vec<Filter>) -> laravel::Result<Vec<Condition>> {
    let conditions = filters.into_iter().map(|filter| {
        serde_json::from_value(json!({ "column": filter.column, "op": filter.op, "value": filter.value }))
    });

    Ok(conditions.collect::<Result<_, _>>()?)
}

#[laravel::input]
#[validate(authenticated)]
pub struct Page {
    #[serde(default)]
    filters: Vec<Filter>,
    /// A column.
    #[serde(default)]
    sort: String,
    #[serde(default)]
    descending: bool,
    #[serde(default)]
    offset: u32,
    #[serde(default = "thousand")]
    #[validate(between(1, 10_000))]
    rows: u32,
}

/// One page of the rows of a dataset, filtered and sorted over all of them, as an Arrow stream.
///
/// The header `X-Preview` holds the number of rows that fit the filters.
pub async fn index(
    project: Project,
    Params((_, node)): Params<(String, String)>,
    Environment(environment): Environment,
    Valid(page): Valid<Page>,
) -> laravel::Result<Response> {
    let question = Asked::Rows(Rows {
        sort: page.sort,
        descending: page.descending,
        offset: page.offset,
        rows: page.rows,
    });
    let about = About {
        node,
        query: String::new(),
        filters: conditions(page.filters)?,
    };
    let situation = project.situation(&environment).await?;
    let answer = engine::answer(situation, Question::Explore(Exploration { about, question })).await?;

    Ok(rows(answer, String::new()))
}
