//! Connections whose driver exists only for Python. They are asked for their rows there.

use indexmap::IndexMap;
use polars::prelude::LazyFrame;
use serde::Serialize;
use serde_json::{Value, json};

use super::Entry;
use crate::Refusal;
use crate::expression::Context;
use crate::flow::Place;
use crate::python::{Answer, Errand, Kind, Python};
use crate::transforms::{DATA, Frames};

fn ask(
    kind: Kind,
    tag: &str,
    connection: &impl Serialize,
    more: Value,
    tables: Frames,
    python: &dyn Python,
) -> Result<Answer, Refusal> {
    let mut settings = json!({ "connection": connection });
    settings["connection"]["type"] = tag.into();

    if let (Some(all), Value::Object(more)) = (settings.as_object_mut(), more) {
        all.extend(more);
    }

    python.run(Errand {
        kind,
        settings,
        tables,
        models: IndexMap::new(),
        context: &Context::default(),
        tags: IndexMap::new(),
    })
}

pub fn scan(tag: &str, connection: &impl Serialize, place: &Place, python: &dyn Python) -> Result<LazyFrame, Refusal> {
    let mut answer = ask(
        Kind::Read,
        tag,
        connection,
        json!({ "place": place }),
        Frames::new(),
        python,
    )?;

    answer
        .tables
        .shift_remove(DATA)
        .ok_or_else(|| Refusal::new("The connection gave no rows").at("connection"))
}

pub fn sink(
    tag: &str,
    connection: &impl Serialize,
    frame: LazyFrame,
    place: &Place,
    python: &dyn Python,
) -> Result<(), Refusal> {
    ask(
        Kind::Write,
        tag,
        connection,
        json!({ "place": place }),
        Frames::from([(DATA.to_owned(), frame)]),
        python,
    )?;

    Ok(())
}

pub fn state(tag: &str, connection: &impl Serialize, place: &Place, python: &dyn Python) -> Result<String, Refusal> {
    let answer = ask(
        Kind::State,
        tag,
        connection,
        json!({ "place": place }),
        Frames::new(),
        python,
    )?;

    Ok(answer.value.as_str().unwrap_or_default().to_owned())
}

pub fn browse(
    tag: &str,
    connection: &impl Serialize,
    prefix: &str,
    python: &dyn Python,
) -> Result<Vec<Entry>, Refusal> {
    let answer = ask(
        Kind::Browse,
        tag,
        connection,
        json!({ "prefix": prefix }),
        Frames::new(),
        python,
    )?;

    serde_json::from_value(answer.value).map_err(|error| Refusal::new(error.to_string()))
}

/// Every connection of this kind is a source in the same way. `state` is only asked for where it can be told.
macro_rules! remote_source {
    ($type:ty, $tag:literal, $identity:expr $(, $stateful:ident)?) => {
        impl super::Source for $type {
            fn identity(&self) -> String {
                let identity: fn(&Self) -> String = $identity;
                identity(self)
            }

            fn scan(
                &self,
                place: &crate::flow::Place,
                python: &dyn crate::python::Python,
            ) -> Result<polars::prelude::LazyFrame, crate::Refusal> {
                super::remote::scan($tag, self, place, python)
            }

            fn sink(
                &self,
                frame: polars::prelude::LazyFrame,
                place: &crate::flow::Place,
                python: &dyn crate::python::Python,
            ) -> Result<(), crate::Refusal> {
                super::remote::sink($tag, self, frame, place, python)
            }

            $(
                fn $stateful(
                    &self,
                    place: &crate::flow::Place,
                    python: &dyn crate::python::Python,
                ) -> Result<String, crate::Refusal> {
                    super::remote::state($tag, self, place, python)
                }
            )?

            fn browse(
                &self,
                prefix: &str,
                python: &dyn crate::python::Python,
            ) -> Result<Vec<super::Entry>, crate::Refusal> {
                super::remote::browse($tag, self, prefix, python)
            }
        }
    };
}

pub(super) use remote_source;
