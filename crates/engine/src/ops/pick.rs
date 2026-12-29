use polars::prelude::*;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use super::fields::ColumnName;
use crate::trace::{Term, text, texts};

/// Columns by their names, or by what they are.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
#[serde(untagged)]
pub enum Chosen {
    Names(Vec<String>),
    Pick(Pick),
}

/// Columns by what they are, so that an op also reaches the ones that are added later.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct Pick {
    #[serde(rename = "type")]
    pub kind: Option<Kind>,
    /// A pattern that is found in the name, such as `^price_`.
    pub name: Option<String>,
    /// Columns to leave out all the same.
    #[serde(default, rename = "except")]
    #[schemars(with = "Vec<ColumnName>")]
    pub except: Vec<String>,
}

#[derive(Clone, Copy, Debug, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "snake_case")]
pub enum Kind {
    Number,
    Text,
    Time,
    Boolean,
}

impl Chosen {
    /// The columns for a method of a frame, with the way that Python writes them.
    pub fn selector(&self) -> (Selector, String) {
        match self {
            Self::Names(names) => (named(names, true), texts(names)),
            Self::Pick(pick) => pick.selector(),
        }
    }

    /// The columns as one expression, which stands for every one of them.
    pub fn each(&self) -> Term {
        let (selector, code) = self.selector();

        match self {
            Self::Names(_) => Term::new(Expr::Selector(selector), format!("pl.col({code})")),
            Self::Pick(_) => Term::new(Expr::Selector(selector), code),
        }
    }
}

impl Pick {
    fn selector(&self) -> (Selector, String) {
        let (mut found, mut code) = match self.kind {
            None => (Selector::Wildcard, "pl.selectors.all()".to_owned()),
            Some(kind) => {
                let (kind, name) = match kind {
                    Kind::Number => (DataTypeSelector::Numeric, "numeric"),
                    Kind::Text => (DataTypeSelector::AnyOf([DataType::String].into()), "string"),
                    Kind::Time => (DataTypeSelector::Temporal, "temporal"),
                    Kind::Boolean => (DataTypeSelector::AnyOf([DataType::Boolean].into()), "boolean"),
                };

                (Selector::ByDType(kind), format!("pl.selectors.{name}()"))
            }
        };

        if let Some(pattern) = &self.name {
            found &= Selector::Matches(pattern.into());
            code = format!("({code} & pl.selectors.matches({}))", text(pattern));
        }

        if !self.except.is_empty() {
            found -= named(&self.except, false);
            code = format!(
                "({code} - pl.selectors.by_name({}, require_all=False))",
                texts(&self.except)
            );
        }

        (found, code)
    }
}

pub fn named<T: AsRef<str>>(names: &[T], strict: bool) -> Selector {
    Selector::ByName {
        names: names.iter().map(|name| name.as_ref().into()).collect(),
        strict,
    }
}
