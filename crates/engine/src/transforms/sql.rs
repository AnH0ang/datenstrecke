use indexmap::IndexMap;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use super::ports::{DATA, Port, Signature};
use super::{Frames, Known, Reads, Trial, Wiring, Work};
use crate::expression::Context;
use crate::flow::Holds;
use crate::python::Functions;
use crate::trace::text;
use crate::{Refusal, sql};

/// Transforms data with one Polars SQL statement. Every input is a table, named by its port.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
pub struct Sql {
    /// One Polars SQL statement.
    query: String,
}

impl Sql {
    fn frames(&self, inputs: &Frames, context: &Context) -> Result<Frames, Refusal> {
        let tables = inputs.iter().map(|(name, frame)| (name.as_str(), frame.clone()));

        Ok(Frames::from([(
            DATA.to_owned(),
            sql::query(tables, &context.render(&self.query)?)?,
        )]))
    }
}

impl Work for Sql {
    fn signature(&self, _: &Wiring, _: &Functions) -> Signature {
        Signature::takes(&[])
            .gives([(DATA, Holds::Table)])
            .and_more(Port::SPARE)
    }

    fn problems(&self, wiring: &Wiring) -> Vec<Refusal> {
        let message = "Name at least one input. Its port is the table name in the query";

        wiring
            .inputs
            .is_empty()
            .then(|| Refusal::new(message).at("inputs"))
            .into_iter()
            .collect()
    }

    fn blamed(&self) -> &'static str {
        "query"
    }

    fn compile(&self, _: &Wiring, reads: &Reads<'_>) -> Result<Frames, Refusal> {
        self.frames(&reads.frames, reads.context)
    }

    fn check(&self, _: &Wiring, trial: &mut Trial<'_>) -> Result<IndexMap<String, Known>, Refusal> {
        let found = self.frames(&trial.frames, trial.context)?;

        Ok(found
            .into_iter()
            .map(|(port, frame)| (port, Known::Table(frame)))
            .collect())
    }

    fn body(&self, wiring: &Wiring, context: &Context) -> Result<Option<Vec<String>>, Refusal> {
        let query = context.render(&self.query)?.trim().replace("\"\"\"", "\\\"\\\"\\\"");
        let tables: Vec<_> = wiring
            .inputs
            .keys()
            .map(|port| format!("{}: {port}", text(port)))
            .collect();
        let mut lines = vec!["    query = \"\"\"".to_owned()];
        lines.extend(query.lines().map(|line| format!("        {line}")));
        lines.push("    \"\"\"".to_owned());
        lines.push(format!(
            "    return pl.SQLContext({{{}}}).execute(query)",
            tables.join(", ")
        ));

        Ok(Some(lines))
    }
}
