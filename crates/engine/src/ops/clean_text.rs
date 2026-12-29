use polars::prelude::*;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use super::pick::Chosen;
use super::round::changed;
use super::{Kit, Step};
use crate::trace::Rows;
use crate::{Refusal, sql};

/// Trims texts and changes their case.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct CleanText {
    columns: Chosen,
    /// Keeps the columns and adds new ones, whose names end with this.
    #[serde(default, skip_serializing_if = "String::is_empty")]
    suffix: String,
    /// Removes blanks at the start and the end.
    #[serde(default = "yes")]
    trim: bool,
    /// Turns several blanks in a row into one.
    #[serde(default)]
    single_spaces: bool,
    /// Whether é stays or becomes e.
    #[serde(default)]
    accents: Accents,
    /// Capital or small letters.
    #[serde(default)]
    case: Case,
    /// Whether an empty text stays or becomes null.
    #[serde(default)]
    empty: Empty,
}

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "snake_case")]
enum Accents {
    #[default]
    Keep,
    Remove,
}

#[derive(Clone, Copy, Debug, Default, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "snake_case")]
enum Case {
    #[default]
    Keep,
    Lower,
    Upper,
    Title,
}

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "snake_case")]
enum Empty {
    #[default]
    Keep,
    Null,
}

const fn yes() -> bool {
    true
}

impl Step for CleanText {
    fn build(&self, rows: Rows, _: &Kit<'_>) -> Result<Rows, Refusal> {
        let mut column = self.columns.each();

        if self.trim {
            column = column.call("str.strip_chars", "", |text| text.str().strip_chars(lit(NULL)));
        }

        if self.single_spaces {
            column = column.call("str.replace_all", r"r'\s+', ' '", |text| {
                text.str().replace_all(lit(r"\s+"), lit(" "), false)
            });
        }

        if self.accents == Accents::Remove {
            column = column
                .call("str.normalize", "'NFKD'", |text| {
                    text.str().normalize(UnicodeForm::NFKD)
                })
                .call("str.replace_all", r"r'\p{M}', ''", |text| {
                    text.str().replace_all(lit(r"\p{M}"), lit(""), false)
                });
        }

        column = match self.case {
            Case::Keep => column,
            Case::Lower => column.call("str.to_lowercase", "", |text| text.str().to_lowercase()),
            Case::Upper => column.call("str.to_uppercase", "", |text| text.str().to_uppercase()),
            Case::Title => column.call("str.to_titlecase", "", |text| mapped(text, sql::titled)),
        };

        if self.empty == Empty::Null {
            column = column.call("replace", "'', None", |text| text.replace(lit(""), lit(NULL)));
        }

        Ok(changed(rows, column, &self.suffix))
    }
}

/// A text column with a function applied to each value.
pub fn mapped(column: Expr, change: fn(&str) -> String) -> Expr {
    column.map(
        move |column| {
            let texts = column.str()?;

            Ok(texts.apply_values(|text| change(text).into()).into_column())
        },
        |_, field| Ok(Field::new(field.name().clone(), DataType::String)),
    )
}
