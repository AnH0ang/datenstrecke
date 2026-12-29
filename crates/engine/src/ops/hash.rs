use polars::prelude::*;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};

use super::pick::Chosen;
use super::round::changed;
use super::{Kit, Step};
use crate::Refusal;
use crate::trace::{Rows, Term, text};

/// Replaces values by their SHA-256 hash. Equal values stay equal.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct Hash {
    columns: Chosen,
    #[serde(default, skip_serializing_if = "String::is_empty")]
    suffix: String,
    /// A text in front of every value, so that nobody can look the hash up.
    #[serde(default)]
    salt: String,
}

impl Step for Hash {
    fn build(&self, rows: Rows, kit: &Kit<'_>) -> Result<Rows, Refusal> {
        let (column, salt) = (self.columns.each(), kit.context.text(&self.salt)?);
        let code = format!("ds.hash_text({}, salt={})", column.code, text(&salt));
        let hashed = column.expr.cast(DataType::String).map(
            move |column| {
                let hashed = column
                    .str()?
                    .apply_values(|value| format!("{:x}", Sha256::digest(format!("{salt}{value}"))).into());

                Ok(hashed.into_column())
            },
            |_, field| Ok(Field::new(field.name().clone(), DataType::String)),
        );

        Ok(changed(rows, Term::new(hashed, code), &self.suffix))
    }
}
