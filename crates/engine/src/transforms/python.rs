use indexmap::IndexMap;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};
use serde_json::{Map, Value};

use super::ports::{Port, Signature};
use super::{Frames, Known, Outcome, Reads, Trial, Wiring, Work};
use crate::Refusal;
use crate::learning::ModelManifest;
use crate::python::{self, Answer, Errand, Functions, Kind, StepFunction};

/// Runs a Python function: its own, or one of the project.
///
/// The arguments of the function are the input ports, and its results the output ports.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
pub struct PythonStep {
    /// Python code. Its last function with type hints is what runs.
    code: Option<String>,
    /// In the place of code: a function of the project, such as `steps.features:bin_recency`.
    #[schemars(regex(pattern = r"^[A-Za-z_][\w.]*:[A-Za-z_]\w*$"))]
    function: Option<String>,
    /// Keyword arguments of the function.
    #[serde(default)]
    params: Map<String, Value>,
}

/// A model that a function returned, as it was logged.
#[derive(Deserialize)]
struct Logged {
    model: ModelManifest,
    #[serde(default)]
    metrics: IndexMap<String, f64>,
}

impl PythonStep {
    fn step(&self, functions: &Functions) -> Option<StepFunction> {
        match (&self.function, &self.code) {
            (Some(reference), _) => functions.get(reference).cloned(),
            (None, Some(code)) => python::inline(code),
            (None, None) => None,
        }
    }

    fn call(&self, kind: Kind, wiring: &Wiring, reads: &Reads<'_>) -> Result<Answer, Refusal> {
        let mut settings = serde_json::to_value(self).unwrap_or_default();
        settings["params"] = reads.context.resolve(&Value::Object(self.params.clone()))?;
        settings["outputs"] = serde_json::to_value(&wiring.outputs).unwrap_or_default();

        reads.python.run(Errand {
            kind,
            settings,
            tables: reads.frames.clone(),
            models: reads.models.clone(),
            context: reads.context,
            tags: reads.tags.clone(),
        })
    }
}

impl Work for PythonStep {
    fn signature(&self, _: &Wiring, functions: &Functions) -> Signature {
        match self.step(functions) {
            Some(step) if !step.trains() && !step.measures() => {
                let inputs = step.inputs.iter().filter_map(|(name, hint)| {
                    Some((
                        name.clone(),
                        Port {
                            holds: Some(hint.holds()?),
                            required: true,
                        },
                    ))
                });

                Signature {
                    inputs: inputs.collect(),
                    outputs: Some(step.ports()),
                    ..Signature::default()
                }
            }
            _ => Signature {
                more: Some(Port::ANY),
                ..Signature::default()
            },
        }
    }

    fn problems(&self, _: &Wiring) -> Vec<Refusal> {
        let found = match (&self.code, &self.function) {
            (Some(code), None) => match python::syntax_error(code) {
                Some((line, message)) => Some(Refusal::new(message).at(format!("code.{line}"))),
                None => python::inline(code).is_none().then(|| {
                    let hints = "pl.LazyFrame, pl.DataFrame or Model";
                    Refusal::new(format!(
                        "Write a function with type hints for its inputs and its result: {hints}"
                    ))
                    .at("code")
                }),
            },
            (None, Some(_)) => None,
            _ => Some(Refusal::new("Give one of code or function").at("code")),
        };

        found.into_iter().collect()
    }

    fn blamed(&self) -> &'static str {
        if self.function.is_some() { "function" } else { "code" }
    }

    fn script(&self) -> Option<&str> {
        self.code.as_deref()
    }

    fn functions(&self) -> Vec<&str> {
        self.function.as_deref().into_iter().collect()
    }

    /// The code counts through its hash, so that a comment rebuilds nothing.
    fn definition(&self, settings: &mut Map<String, Value>) {
        settings.remove("code");
    }

    fn compile(&self, wiring: &Wiring, reads: &Reads<'_>) -> Result<Frames, Refusal> {
        let answer = self.call(Kind::Step, wiring, reads)?;

        if answer.value.as_object().is_some_and(|models| !models.is_empty()) {
            return Err(Refusal::new(
                "The function returns a model, which cannot be read as a table",
            ));
        }

        Ok(answer.tables)
    }

    /// Only the function itself knows its columns. It is asked with tables that have no rows, if it takes and gives
    /// nothing but plans.
    fn check(&self, wiring: &Wiring, trial: &mut Trial<'_>) -> Result<IndexMap<String, Known>, Refusal> {
        let step = self.code.as_deref().and_then(python::inline);

        if let Some(step) = &step {
            step.params_check(self.params.keys())?;
        }

        let Some(python) = trial.python.filter(|_| step.is_none_or(|step| step.is_lazy())) else {
            return Ok(IndexMap::new());
        };
        let reads = Reads {
            context: trial.context,
            frames: trial.frames.clone(),
            models: IndexMap::new(),
            python,
            tags: IndexMap::new(),
        };
        let answer = self.call(Kind::Check, wiring, &reads)?;

        Ok(answer
            .tables
            .into_iter()
            .map(|(port, frame)| (port, Known::Table(frame)))
            .collect())
    }

    fn run(&self, wiring: &Wiring, reads: &Reads<'_>) -> Result<IndexMap<String, Outcome>, Refusal> {
        let mut answer = self.call(Kind::Step, wiring, reads)?;
        let models: IndexMap<String, Logged> = match answer.value.take() {
            Value::Null => IndexMap::new(),
            value => serde_json::from_value(value).map_err(|error| Refusal::new(error.to_string()))?,
        };
        // A model comes with some of the rows that it learned from, as a table of the same port.
        let mut found: IndexMap<String, Outcome> = IndexMap::new();

        for (port, Logged { model, metrics }) in models {
            let sample = answer
                .tables
                .shift_remove(&port)
                .map(polars::prelude::LazyFrame::collect)
                .transpose()?;
            found.insert(
                port,
                Outcome {
                    model: Some(model),
                    metrics,
                    sample,
                    ..Outcome::default()
                },
            );
        }

        found.extend(answer.tables.into_iter().map(|(port, frame)| (port, frame.into())));

        Ok(found)
    }
}
