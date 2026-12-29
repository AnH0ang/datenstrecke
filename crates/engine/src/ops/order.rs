use std::sync::LazyLock;

use polars::prelude::*;
use regex::Regex;
use serde::{Deserialize, Deserializer};

use crate::trace::{texts, truth};

static TERM: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(r#"(?i)^\s*"?(.+?)"?(?:\s+(ASC|DESC))?(?:\s+NULLS\s+(FIRST|LAST))?\s*$"#)
        .expect("the pattern is written in this file")
});

/// What terms such as `spend DESC NULLS LAST` say.
pub struct Order {
    pub columns: Vec<String>,
    pub options: SortMultipleOptions,
    pub code: String,
}

pub fn read(terms: &[String]) -> Order {
    let (mut columns, mut descending, mut nulls_last) = (Vec::new(), Vec::new(), Vec::new());

    for found in terms.iter().filter_map(|term| TERM.captures(term)) {
        let says = |index: usize, word: &str| {
            found
                .get(index)
                .is_some_and(|text| text.as_str().eq_ignore_ascii_case(word))
        };

        columns.push(found[1].to_owned());
        descending.push(says(2, "DESC"));
        nulls_last.push(says(3, "LAST"));
    }

    let flags = |values: &[bool]| {
        format!(
            "[{}]",
            values.iter().map(|value| truth(*value)).collect::<Vec<_>>().join(", ")
        )
    };
    let code = format!(
        "{}, descending={}, nulls_last={}, maintain_order=True",
        texts(&columns),
        flags(&descending),
        flags(&nulls_last)
    );
    let options = SortMultipleOptions::default()
        .with_order_descending_multi(descending)
        .with_nulls_last_multi(nulls_last)
        .with_maintain_order(true);

    Order { columns, options, code }
}

/// One term may stand without a list around it.
pub fn terms<'de, D: Deserializer<'de>>(deserializer: D) -> Result<Vec<String>, D::Error> {
    #[derive(Deserialize)]
    #[serde(untagged)]
    enum Terms {
        One(String),
        Many(Vec<String>),
    }

    Ok(match Terms::deserialize(deserializer)? {
        Terms::One(term) => vec![term],
        Terms::Many(terms) => terms,
    })
}
