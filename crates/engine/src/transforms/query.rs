use indexmap::IndexMap;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};
use serde_json::{Map, Value};

use super::ports::{DATA, Port, Signature};
use super::steps::{self, Placed};
use super::{Frames, Known, Reads, Trial, Wiring, Work};
use crate::Refusal;
use crate::expression::Context;
use crate::flow::Holds;
use crate::ops::Op;
use crate::python::Functions;

/// Transforms a table with an ordered list of ops.
///
/// Joins read the other inputs by their port, and an op can write the rows it leaves out to an output of its own.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
pub struct Query {
    /// The steps, applied in order to the input `data`.
    pub ops: Vec<Op>,
}

impl Query {
    fn steps(&self) -> Vec<Placed<'_>> {
        self.ops
            .iter()
            .enumerate()
            .map(|(index, op)| Placed {
                place: format!("ops.{index}.{}", op.tag()),
                op,
            })
            .collect()
    }
}

impl Work for Query {
    fn signature(&self, _: &Wiring, _: &Functions) -> Signature {
        let others = self.ops.iter().flat_map(Op::writes);

        Signature::takes(&[(DATA, Port::TABLE)])
            .gives(std::iter::once(DATA).chain(others).map(|port| (port, Holds::Table)))
            .and_more(Port::SPARE)
    }

    fn problems(&self, _: &Wiring) -> Vec<Refusal> {
        let mut taken = vec![DATA];
        let mut found = Vec::new();

        for Placed { place, op } in self.steps() {
            for port in op.writes() {
                if taken.contains(&port) {
                    let message = format!("The output {port} is already written. Choose another name");
                    found.push(Refusal::new(message).at(&place));
                }

                taken.push(port);
            }

            found.extend(op.problem().map(|error| {
                let field = [place.as_str(), &error.field]
                    .into_iter()
                    .filter(|part| !part.is_empty())
                    .collect::<Vec<_>>();
                let field = field.join(".");
                error.at(field)
            }));
        }

        found
    }

    fn mentions(&self) -> Vec<(String, String)> {
        let read = self
            .steps()
            .into_iter()
            .filter(|step| step.op.enabled || !step.op.writes().is_empty());

        read.flat_map(|step| {
            step.op
                .reads()
                .into_iter()
                .map(|port| (format!("{}.with", step.place), port.to_owned()))
                .collect::<Vec<_>>()
        })
        .collect()
    }

    /// A disabled op counts as little as a deleted one, unless it has an output, which is then empty. What is only
    /// shown, such as a comment, never counts.
    fn definition(&self, settings: &mut Map<String, Value>) {
        let kept = self
            .ops
            .iter()
            .filter(|op| op.enabled || !op.writes().is_empty())
            .map(|op| {
                let mut settings = op.settings();

                if !op.enabled {
                    settings["enabled"] = false.into();
                }

                settings
            });

        settings.insert("ops".to_owned(), kept.collect());
    }

    fn compile(&self, _: &Wiring, reads: &Reads<'_>) -> Result<Frames, Refusal> {
        steps::compile(&self.steps(), reads)
    }

    fn check(&self, _: &Wiring, trial: &mut Trial<'_>) -> Result<IndexMap<String, Known>, Refusal> {
        steps::check(&self.steps(), trial)
    }

    fn body(&self, wiring: &Wiring, context: &Context) -> Result<Option<Vec<String>>, Refusal> {
        steps::body(&self.steps(), wiring, context).map(Some)
    }
}
