use indexmap::IndexMap;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use super::{Found, Rule, Subject, Verdict};
use crate::{Refusal, types};

/// Columns and types match a pinned contract.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
pub struct Contract(#[schemars(extend("minProperties" = 1))] IndexMap<String, String>);

impl Rule for Contract {
    fn verdict(&self, _: &Found, subject: &Subject<'_>) -> Result<Verdict, Refusal> {
        let schema = subject.frame.clone().collect_schema()?;
        let mut broken = Vec::new();

        for (column, wanted) in &self.0 {
            match schema.get(column) {
                None => broken.push(format!("{column} is missing")),
                Some(kind) if *kind != types::parse(wanted)? => {
                    broken.push(format!("{column} is {}, expected {wanted}", types::name(kind)));
                }
                Some(_) => {}
            }
        }

        #[expect(clippy::cast_precision_loss, reason = "there are not that many columns")]
        let count = broken.len() as f64;

        Ok(Verdict::of(broken.is_empty(), broken.join(", ")).with(count))
    }

    fn problem(&self) -> Option<Refusal> {
        self.0
            .iter()
            .find_map(|(column, kind)| Some(types::parse(kind).err()?.at(column)))
    }
}
