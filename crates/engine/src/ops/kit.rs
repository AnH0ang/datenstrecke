use indexmap::IndexMap;
use polars::prelude::*;

pub use super::pick::named;
use crate::expression::{Context, quoted};
use crate::trace::{Rows, text};
use crate::{Refusal, sql};

/// What an op may use besides the rows it works on.
pub struct Kit<'a> {
    /// The inputs of the transform, by port.
    pub inputs: &'a IndexMap<String, LazyFrame>,
    pub context: &'a Context,
    /// Whether the steps are only written down. The frames have no columns then, so nothing may ask for one.
    pub written: bool,
}

impl Kit<'_> {
    /// The rows of another input.
    pub fn input(&self, port: &str) -> Result<LazyFrame, Refusal> {
        self.inputs
            .get(port)
            .cloned()
            .ok_or_else(|| Refusal::new(format!("No input {port}. Name it in inputs to read it here")).at("with"))
    }
}

/// Adds columns by their SQL, or replaces them. All of them read the old values, also when one replaces what another
/// one reads.
///
/// They run as a query, which knows the types of the columns. That decides what a cast of a text to a time does.
pub fn computed(rows: Rows, columns: &[(String, String)], kit: &Kit<'_>) -> Result<Rows, Refusal> {
    let terms = columns
        .iter()
        .map(|(name, sql)| format!("pl.sql_expr({}).alias({})", text(sql), text(name)));
    let code = format!("{}.with_columns({})", rows.code, terms.collect::<Vec<_>>().join(", "));

    if kit.written {
        return Ok(Rows { code, ..rows });
    }

    let mut frame = rows.frame;
    let known = frame.collect_schema()?;
    let mut selected: IndexMap<&str, String> = known.iter_names().map(|name| (name.as_str(), quoted(name))).collect();

    for (name, sql) in columns {
        selected.insert(name, format!("({sql}) AS {}", quoted(name)));
    }

    let selected: Vec<_> = selected.into_values().collect();

    Ok(Rows::new(
        select(frame, &format!("SELECT {} FROM self", selected.join(", ")))?,
        code,
    ))
}

/// The rows for which a condition is true, as a query as well.
pub fn filtered(rows: Rows, condition: &str, kit: &Kit<'_>) -> Result<Rows, Refusal> {
    let code = format!("{}.filter(pl.sql_expr({}))", rows.code, text(condition));
    let frame = if kit.written {
        rows.frame
    } else {
        select(rows.frame, &format!("SELECT * FROM self WHERE {condition}"))?
    };

    Ok(Rows::new(frame, code))
}

/// A statement over one frame, which it calls `self`.
pub fn select(frame: LazyFrame, statement: &str) -> Result<LazyFrame, Refusal> {
    Ok(sql::query([("self", frame)], statement)?)
}
