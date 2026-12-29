use datenstrecke_engine::explore::Exploration;
use datenstrecke_engine::plan::Step;
use datenstrecke_engine::preview::PreviewRequest;
use datenstrecke_engine::{Refusal, check, flowtest, plan, preview, profile, questions};
use indexmap::IndexMap;
use laravel::time::Timestamp;
use polars::prelude::*;
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};

use super::Situation;
use crate::services::git::Repository;
use crate::support::Problem;

/// What somebody wants to know while they wait for it.
#[derive(Clone, Debug, Serialize, Deserialize)]
#[serde(tag = "ask", rename_all = "snake_case")]
pub enum Question {
    /// Diagnostics and schemas, and the state of every step.
    Inspect,
    Plan {
        targets: Vec<String>,
        force: bool,
    },
    Preview(PreviewRequest),
    Profile(PreviewRequest),
    Explore(Exploration),
    /// About one version of a model, or about the evaluation of one.
    Model {
        node: String,
        fingerprint: String,
        question: Value,
    },
    /// The training of a version of a model, as the text of a marimo notebook.
    Notebook {
        node: String,
        fingerprint: String,
    },
    Browse {
        connection: String,
        prefix: String,
    },
    Test,
}

pub struct Answer {
    pub value: Value,
    /// Rows as an Arrow stream, for a question that asks for rows.
    pub rows: Option<Vec<u8>>,
}

impl From<Value> for Answer {
    fn from(value: Value) -> Self {
        Self { value, rows: None }
    }
}

/// Finds the answer. This computes, so it belongs on a thread that may be busy.
pub fn ask(situation: &Situation, question: &Question) -> laravel::Result<Answer> {
    let workspace = situation.workspace()?;

    Ok(match question {
        Question::Inspect => {
            let steps = states(&workspace);
            let mut answer = json!(check::project(&workspace, true));
            answer["steps"] = json!(steps);

            answer.into()
        }
        Question::Plan { targets, force } => {
            valid(&workspace.project)?;

            json!(plan::create(&workspace, targets, *force, now()).map_err(Problem::from)?).into()
        }
        Question::Preview(request) => {
            let (rows, answer) = preview::read(&workspace, request).map_err(Problem::from)?;

            Answer {
                value: json!(answer),
                rows: Some(arrow(rows)?),
            }
        }
        Question::Profile(request) => json!(profile::read(&workspace, request).map_err(Problem::from)?).into(),
        Question::Explore(exploration) => {
            let found = exploration.explore(&workspace).map_err(Problem::from)?;
            let mut value = found.answer;
            value["datasets"] = json!(exploration.datasets(&workspace));

            Answer {
                value,
                rows: found.rows.map(arrow).transpose()?,
            }
        }
        Question::Model {
            node,
            fingerprint,
            question,
        } => questions::ask(&workspace, node, fingerprint, question)
            .map_err(Problem::from)?
            .into(),
        Question::Notebook { node, fingerprint } => questions::notebook(&workspace, node, fingerprint)
            .map_err(Problem::from)?
            .into(),
        Question::Browse { connection, prefix } => {
            let found = workspace
                .connections
                .get(connection)
                .ok_or_else(|| Problem::new("unknown_connection", format!("No connection {connection}")))?;

            json!(found.browse(prefix, &*workspace.python).map_err(Problem::from)?).into()
        }
        Question::Test => {
            let root = Repository::open(&situation.slug)?.checkout(&situation.commit)?;

            json!({ "tests": flowtest::run(&workspace, &root) }).into()
        }
    })
}

fn now() -> Timestamp {
    laravel::now().timestamp()
}

/// Refuses a project with errors, and names the first one.
fn valid(project: &datenstrecke_engine::project::Project) -> laravel::Result<()> {
    let mut errors = project.errors();
    let Some(first) = errors.next() else { return Ok(()) };
    let more = match errors.count() {
        0 => String::new(),
        more => format!(" and {more} more"),
    };
    let message = format!("{}:{}: {}{more}", first.file, first.line, first.message);

    Err(Problem::new("invalid_project", message).into())
}

/// Every step with what is current and why the rest is stale. Nothing is known about a project with errors.
fn states(workspace: &datenstrecke_engine::workspace::Workspace) -> IndexMap<String, Value> {
    let project = &workspace.project;

    if project.errors().next().is_some() {
        return IndexMap::new();
    }

    let steps = |targets: &[String]| -> Result<Vec<Step>, Refusal> {
        Ok(plan::create(workspace, targets, false, now())?.steps)
    };
    let mut found = IndexMap::new();
    let mut take = |steps: Vec<Step>, wanted: &dyn Fn(&str) -> bool| {
        for step in steps.into_iter().filter(|step| wanted(&step.node)) {
            let value = json!({
                "type": step.kind,
                "outputs": step.outputs,
                "action": step.action,
                "reason": step.reason,
                "fingerprint": step.fingerprint,
                "settled": step.settled,
            });
            found.insert(step.node, value);
        }
    };
    // A step that runs only on request is shown as if it had been asked for.
    let on_request: Vec<_> = project
        .order()
        .iter()
        .filter(|name| project.explicit(name))
        .cloned()
        .collect();
    let asked = if on_request.is_empty() {
        Ok(Vec::new())
    } else {
        steps(&on_request)
    };

    match (asked, steps(&[])) {
        (Ok(asked), Ok(normal)) => {
            take(asked.clone(), &|_| true);
            take(normal, &|_| true);
            take(asked, &|node| on_request.iter().any(|name| name == node));
        }
        // A source that does not answer leaves the diagnostics as they are, and the states unknown.
        (Err(error), _) | (_, Err(error)) => tracing::info!("The states of the steps are not known: {error}"),
    }

    found
}

/// Rows as an Arrow stream, in a form that every reader knows.
pub fn arrow(mut rows: DataFrame) -> laravel::Result<Vec<u8>> {
    let mut written = Vec::new();
    IpcStreamWriter::new(&mut written)
        .with_compat_level(CompatLevel::oldest())
        .finish(&mut rows)?;

    Ok(written)
}
