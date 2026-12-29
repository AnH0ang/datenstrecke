use std::collections::BTreeMap;

use datenstrecke_engine::preview::PreviewRequest;
use datenstrecke_engine::sample::{Kind, Sample};
use laravel::prelude::*;
use serde_json::{Map, Value};

use crate::access::{Scope, branch_of};
use crate::http::middleware::{Caller, Environment, Subject};
use crate::models::Project;
use crate::services::blocking;
use crate::services::engine::{self, Answer, Question, Situation};
use crate::support::Problem;

/// Unsaved text of flows and of the manifest, by path.
type Overrides = BTreeMap<String, String>;

/// The environment with unsaved text in it.
///
/// A check runs the code of python transforms, so trying code out takes the same scope as saving it.
pub(super) async fn tried(
    overrides: Overrides,
    project: &Project,
    caller: &Caller,
    environment: &str,
) -> laravel::Result<Situation> {
    let overrides = engine::overrides(overrides)?;

    if !overrides.is_empty() && !caller.grants.allow(Scope::CodeWrite, &project.slug, "") {
        let (slug, branch) = (project.slug.clone(), branch_of(environment).to_owned());
        let files = overrides
            .iter()
            .map(|(path, text)| (path.clone(), Some(text.clone())))
            .collect();

        if blocking(move || engine::brings_code(&slug, &[&branch], &files)).await? {
            return Err(Problem::forbidden(format!("Missing scope {}", Scope::CodeWrite)).into());
        }
    }

    Ok(Situation {
        overrides,
        ..project.situation(environment).await?
    })
}

#[laravel::input]
#[validate(authenticated)]
pub struct Preview {
    #[serde(default)]
    overrides: Overrides,
    /// A dataset or a transform.
    #[validate(required)]
    node: String,
    /// For a transform: the output port.
    #[serde(default)]
    output: String,
    /// For a query transform: how many ops to apply.
    ops: Option<usize>,
    #[serde(default = "thousand")]
    #[validate(between(1, 10_000))]
    rows: u32,
    /// How many rows of each input to read.
    #[serde(default = "many")]
    #[validate(between(1, 10_000_000))]
    limit: u32,
    /// Which rows of the inputs to read. The first ones without it.
    sample: Option<Taken>,
    /// Answers with the most frequent values of this column, as `value` and `count`, and not with rows.
    #[serde(default)]
    column: String,
    /// The index of a check whose failing rows are wanted.
    violations: Option<usize>,
    #[serde(default)]
    params: Map<String, Value>,
}

#[laravel::input]
struct Taken {
    #[validate(one_of(["first", "last", "random", "key", "filter"]))]
    kind: String,
    /// The column of `key`, or the condition of `filter`.
    #[serde(default)]
    by: String,
}

impl From<Taken> for Sample {
    fn from(taken: Taken) -> Self {
        let kind = match taken.kind.as_str() {
            "last" => Kind::Last,
            "random" => Kind::Random,
            "key" => Kind::Key,
            "filter" => Kind::Filter,
            _ => Kind::First,
        };

        Self { kind, by: taken.by }
    }
}

pub(super) fn thousand() -> u32 {
    1_000
}

fn many() -> u32 {
    100_000
}

impl Preview {
    pub(super) async fn asked(
        self,
        project: &Project,
        caller: &Caller,
        environment: &str,
    ) -> laravel::Result<(Situation, PreviewRequest)> {
        let situation = tried(self.overrides, project, caller, environment).await?;
        let request = PreviewRequest {
            node: self.node,
            output: self.output,
            ops: self.ops,
            rows: self.rows,
            limit: self.limit,
            sample: self.sample.map(Into::into).unwrap_or_default(),
            column: self.column,
            violations: self.violations,
        };

        Ok((
            Situation {
                params: self.params.into_iter().collect(),
                ..situation
            },
            request,
        ))
    }
}

/// The rows of a dataset, or of what a transform would write, as an Arrow stream.
///
/// The header `X-Preview` holds what is known about them.
pub async fn store(
    project: Project,
    caller: Caller,
    Environment(environment): Environment,
    Valid(input): Valid<Preview>,
) -> laravel::Result<Response> {
    let (situation, request) = input.asked(&project, &caller, &environment).await?;
    let subject = request.node.clone();
    let answer = engine::answer(situation, Question::Preview(request)).await?;

    Ok(rows(answer, subject))
}

/// Rows as an Arrow stream, with the rest of the answer in a header.
pub(super) fn rows(answer: Answer, subject: String) -> Response {
    let mut response = answer
        .rows
        .unwrap_or_default()
        .with_header("content-type", "application/vnd.apache.arrow.stream")
        .with_header("x-preview", ascii(&answer.value));
    response.extensions_mut().insert(Subject(subject));

    response
}

/// JSON that fits into a header, which takes no letters beyond ASCII.
fn ascii(value: &Value) -> String {
    let mut text = String::new();

    for char in value.to_string().chars() {
        if char.is_ascii() {
            text.push(char);
        } else {
            for unit in char.encode_utf16(&mut [0; 2]) {
                text.push_str(&format!("\\u{unit:04x}"));
            }
        }
    }

    text
}
