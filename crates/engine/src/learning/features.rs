//! Which columns a model learns from.

use polars::prelude::{DataType, Schema};

use crate::names::column_missing;
use crate::{Refusal, types};

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Treatment {
    Numeric,
    Text,
}

pub fn is_number(kind: &DataType) -> bool {
    kind.is_primitive_numeric() || kind.is_decimal()
}

/// How a column reaches the estimator.
pub fn treatment(name: &str, kind: &DataType) -> Result<Treatment, Refusal> {
    match kind {
        DataType::Boolean | DataType::Null => Ok(Treatment::Numeric),
        kind if is_number(kind) => Ok(Treatment::Numeric),
        DataType::String | DataType::Categorical(..) | DataType::Enum(..) => Ok(Treatment::Text),
        kind => Err(Refusal::new(format!(
            "{name} is {}. Turn it into a number or a category in a query node, or exclude it",
            types::name(kind)
        ))
        .at("features")),
    }
}

/// An error for the first name that the table does not have.
pub fn known<'a>(schema: &Schema, names: impl IntoIterator<Item = &'a String>, field: &str) -> Result<(), Refusal> {
    let columns: Vec<_> = schema.iter_names().map(polars::prelude::PlSmallStr::as_str).collect();

    match names.into_iter().find(|name| !schema.contains(name.as_str())) {
        Some(name) => Err(Refusal::new(column_missing(name, &columns)).at(field)),
        None => Ok(()),
    }
}

/// The feature columns, checked against the schema of the input.
pub fn choose(
    schema: &Schema,
    target: &String,
    features: &[String],
    exclude: &[String],
) -> Result<Vec<String>, Refusal> {
    known(schema, [target], "target")?;
    known(schema, features, "features")?;
    known(schema, exclude, "exclude")?;

    let chosen: Vec<_> = if features.is_empty() {
        let others = schema.iter_names().map(ToString::to_string);
        others
            .filter(|name| name != target && !exclude.contains(name))
            .collect()
    } else {
        features.to_vec()
    };

    if chosen.contains(target) {
        return Err(Refusal::new(format!("The target {target} cannot be a feature")).at("features"));
    }

    for name in &chosen {
        treatment(name, schema.try_get(name)?)?;
    }

    Ok(chosen)
}
