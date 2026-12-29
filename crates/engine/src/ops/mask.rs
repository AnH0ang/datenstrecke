use polars::prelude::*;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use super::pick::Chosen;
use super::round::changed;
use super::{Kit, Step};
use crate::Refusal;
use crate::trace::{Rows, Term, text};

/// Hides the characters of a text.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct Mask {
    columns: Chosen,
    #[serde(default, skip_serializing_if = "String::is_empty")]
    suffix: String,
    /// How many characters stay readable at the start.
    #[serde(default)]
    first: usize,
    /// How many characters stay readable at the end.
    #[serde(default)]
    last: usize,
    /// What hides a character.
    #[serde(default = "star")]
    character: char,
}

const fn star() -> char {
    '*'
}

impl Step for Mask {
    fn build(&self, rows: Rows, _: &Kit<'_>) -> Result<Rows, Refusal> {
        let (first, last, character) = (self.first, self.last, self.character);
        let column = self.columns.each();
        let code = format!(
            "ds.mask_text({}, first={first}, last={last}, character={})",
            column.code,
            text(&character.to_string())
        );
        let masked = column.expr.cast(DataType::String).map(
            move |column| {
                Ok(column
                    .str()?
                    .apply_values(|value| hidden(value, first, last, character).into())
                    .into_column())
            },
            |_, field| Ok(Field::new(field.name().clone(), DataType::String)),
        );

        Ok(changed(rows, Term::new(masked, code), &self.suffix))
    }
}

/// A text that is no longer than what may be read would be shown as a whole, so all of it is hidden.
fn hidden(text: &str, first: usize, last: usize, character: char) -> String {
    let length = text.chars().count();
    let readable = |place: usize| length > first + last && (place < first || place >= length - last);

    text.chars()
        .enumerate()
        .map(|(place, part)| if readable(place) { part } else { character })
        .collect()
}
