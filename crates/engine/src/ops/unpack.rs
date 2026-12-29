use indexmap::IndexMap;
use polars::prelude::*;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use super::fields::ColumnName;
use super::{Kit, Step};
use crate::trace::{Rows, Term, text};
use crate::{Refusal, types};

/// Turns the fields of JSON objects into columns.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct Unpack {
    /// A struct, or a text that holds JSON objects.
    #[schemars(with = "ColumnName")]
    column: String,
    /// Field to Polars type, such as `address.city: String`. A struct needs none.
    #[serde(default)]
    fields: IndexMap<String, String>,
    /// How the names of the new columns start.
    #[serde(default)]
    prefix: String,
}

impl Step for Unpack {
    fn build(&self, mut rows: Rows, kit: &Kit<'_>) -> Result<Rows, Refusal> {
        let shown: Vec<_> = self
            .fields
            .iter()
            .map(|(path, name)| format!("{}: {}", text(path), text(name)))
            .collect();
        let code = format!(
            "{}.pipe(ds.unpack, {}, {{{}}}, prefix={})",
            rows.code,
            text(&self.column),
            shown.join(", "),
            text(&self.prefix)
        );

        if kit.written {
            return Ok(Rows { code, ..rows });
        }

        let kind = rows.frame.collect_schema()?.get(&self.column).cloned();
        let fields: Vec<(String, Option<DataType>)> = match &kind {
            Some(DataType::Struct(inner)) if self.fields.is_empty() => {
                inner.iter().map(|field| (field.name().to_string(), None)).collect()
            }
            _ if self.fields.is_empty() => {
                return Err(Refusal::new(format!(
                    "{} is no struct. Say which fields of the text to take, and their types",
                    self.column
                )));
            }
            _ => self
                .fields
                .iter()
                .map(|(path, name)| {
                    Ok((
                        path.clone(),
                        Some(types::parse(name).map_err(|error| error.at(format!("fields.{path}")))?),
                    ))
                })
                .collect::<Result<_, Refusal>>()?,
        };
        let columns: Vec<_> = fields
            .into_iter()
            .map(|(path, wanted)| {
                let column = col(self.column.as_str());
                let read = match &kind {
                    Some(DataType::Struct(_)) => field_of_struct(column, &path, wanted),
                    _ => field_of_text(column, &path, &wanted.unwrap_or(DataType::String)),
                };

                Term::new(read.alias(format!("{}{}", self.prefix, path.replace('.', "_"))), "")
            })
            .collect();

        Ok(Rows::new(rows.with_columns(&columns).frame, code))
    }
}

fn field_of_struct(column: Expr, path: &str, wanted: Option<DataType>) -> Expr {
    let found = path
        .split('.')
        .fold(column, |column, part| column.struct_().field_by_name(part));

    match wanted {
        Some(kind) => found.strict_cast(kind),
        None => found,
    }
}

/// A value of a JSON text as a type. One that does not fit becomes null.
fn field_of_text(column: Expr, path: &str, wanted: &DataType) -> Expr {
    let found = column.str().json_path_match(lit(format!("$.{path}")));

    match wanted {
        DataType::Boolean => when(found.clone().eq(lit("true")))
            .then(lit(true))
            .when(found.eq(lit("false")))
            .then(lit(false))
            .otherwise(lit(NULL)),
        DataType::Date | DataType::Datetime(..) | DataType::Time => found.str().strptime(
            wanted.clone(),
            StrptimeOptions {
                strict: false,
                ..Default::default()
            },
            lit("raise"),
        ),
        kind if kind.is_nested() => found.str().json_decode(kind.clone()),
        kind => found.cast(kind.clone()),
    }
}
