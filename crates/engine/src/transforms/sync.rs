use indexmap::IndexMap;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use super::ports::{DATA, Port, Signature};
use super::{Frames, Known, Reads, Trial, Wiring, Work};
use crate::Refusal;
use crate::flow::Holds;
use crate::python::Functions;

/// Copies a table unchanged, to give it another place.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
pub struct Sync {}

fn input(frames: &Frames) -> Result<Frames, Refusal> {
    let frame = frames
        .get(DATA)
        .cloned()
        .ok_or_else(|| Refusal::new("The input data is missing").at("inputs"))?;

    Ok(Frames::from([(DATA.to_owned(), frame)]))
}

impl Work for Sync {
    fn signature(&self, _: &Wiring, _: &Functions) -> Signature {
        Signature::takes(&[(DATA, Port::TABLE)]).gives([(DATA, Holds::Table)])
    }

    fn compile(&self, _: &Wiring, reads: &Reads<'_>) -> Result<Frames, Refusal> {
        input(&reads.frames)
    }

    fn check(&self, _: &Wiring, trial: &mut Trial<'_>) -> Result<IndexMap<String, Known>, Refusal> {
        Ok(input(&trial.frames)?
            .into_iter()
            .map(|(port, frame)| (port, Known::Table(frame)))
            .collect())
    }
}
