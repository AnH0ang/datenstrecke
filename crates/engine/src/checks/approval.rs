use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use super::{Found, Rule, Status, Subject, Verdict};
use crate::Refusal;
use crate::expression::Context;

/// The environment in which a person approves the new snapshot.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
pub struct Approval(String);

impl Rule for Approval {
    /// A snapshot that needed no approval on a branch still needs one where it is asked for.
    fn salt(&self, context: &Context) -> Option<String> {
        (context.environment != self.0).then(|| context.environment.clone())
    }

    fn verdict(&self, _: &Found, subject: &Subject<'_>) -> Result<Verdict, Refusal> {
        Ok(if subject.context.environment != self.0 {
            Verdict::passed(format!("asked only in {}", self.0))
        } else if subject.approved {
            Verdict::passed("approved")
        } else {
            Verdict::new(Status::Waiting, "waits for a person")
        })
    }
}
