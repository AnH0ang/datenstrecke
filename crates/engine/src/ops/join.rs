use indexmap::IndexMap;
use polars::prelude::*;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use super::fields::OutputPort;
use super::{Kit, Step};
use crate::Refusal;
use crate::trace::{Rows, text, texts};

/// Adds the columns of another input.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct Join {
    /// The input to join, by its port.
    with: String,
    /// Key columns with the same name on both sides.
    #[serde(default)]
    on: Vec<String>,
    #[serde(default)]
    left_on: Vec<String>,
    #[serde(default)]
    right_on: Vec<String>,
    #[serde(default)]
    how: How,
    #[serde(default = "right")]
    suffix: String,
    /// An output that gets the rows from here without a match.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    #[schemars(with = "Option<OutputPort>")]
    unmatched: Option<String>,
    /// An output that gets the rows of the other input without a match.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    #[schemars(with = "Option<OutputPort>")]
    unmatched_with: Option<String>,
}

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "snake_case")]
enum How {
    #[default]
    Inner,
    Left,
    Right,
    Full,
    Semi,
    Anti,
    Cross,
}

impl How {
    const fn polars(self) -> (JoinType, &'static str) {
        match self {
            Self::Inner => (JoinType::Inner, "inner"),
            Self::Left => (JoinType::Left, "left"),
            Self::Right => (JoinType::Right, "right"),
            Self::Full => (JoinType::Full, "full"),
            Self::Semi => (JoinType::Semi, "semi"),
            Self::Anti => (JoinType::Anti, "anti"),
            Self::Cross => (JoinType::Cross, "cross"),
        }
    }
}

pub fn right() -> String {
    "_right".to_owned()
}

pub fn columns(names: &[String]) -> Vec<Expr> {
    names.iter().map(|name| col(name.as_str())).collect()
}

impl Join {
    fn keys(&self) -> (&[String], &[String]) {
        if self.on.is_empty() {
            (&self.left_on, &self.right_on)
        } else {
            (&self.on, &self.on)
        }
    }
}

impl Step for Join {
    fn reads(&self) -> Vec<&str> {
        vec![&self.with]
    }

    fn writes(&self) -> Vec<&str> {
        [&self.unmatched, &self.unmatched_with]
            .into_iter()
            .flatten()
            .map(String::as_str)
            .collect()
    }

    fn build(&self, rows: Rows, kit: &Kit<'_>) -> Result<Rows, Refusal> {
        let ((how, word), (left, right)) = (self.how.polars(), self.keys());
        let mut joined = rows
            .frame
            .join_builder()
            .with(kit.input(&self.with)?)
            .how(how)
            .suffix(self.suffix.as_str());
        let mut code = vec![self.with.clone()];

        joined = joined.maintain_order(MaintainOrderJoin::LeftRight);

        if self.how != How::Cross {
            joined = joined.left_on(columns(left)).right_on(columns(right));

            if self.on.is_empty() {
                code.extend([format!("left_on={}", texts(left)), format!("right_on={}", texts(right))]);
            } else {
                code.push(format!("on={}", texts(left)));
            }
        }

        code.extend([
            format!("how='{word}'"),
            format!("suffix={}", text(&self.suffix)),
            "maintain_order='left_right'".to_owned(),
        ]);

        if self.how == How::Full && !self.on.is_empty() {
            joined = joined.coalesce(JoinCoalesce::CoalesceColumns);
            code.push("coalesce=True".to_owned());
        }

        Ok(Rows::new(
            joined.finish()?,
            format!("{}.join({})", rows.code, code.join(", ")),
        ))
    }

    fn aside(&self, rows: &Rows, kit: &Kit<'_>) -> Result<IndexMap<String, Rows>, Refusal> {
        let ((left, right), other) = (self.keys(), Rows::new(kit.input(&self.with)?, &*self.with));
        let mut found = IndexMap::new();

        if let Some(port) = &self.unmatched {
            found.insert(port.clone(), without(rows.clone(), other.clone(), left, right)?);
        }

        if let Some(port) = &self.unmatched_with {
            found.insert(port.clone(), without(other, rows.clone(), right, left)?);
        }

        Ok(found)
    }
}

/// The rows that have no partner on the other side.
fn without(rows: Rows, other: Rows, left: &[String], right: &[String]) -> Result<Rows, Refusal> {
    let arguments = format!(
        "{}, left_on={}, right_on={}, how='anti'",
        other.code,
        texts(left),
        texts(right)
    );

    let frame = rows.frame.join(
        other.frame,
        columns(left),
        columns(right),
        JoinArgs::new(JoinType::Anti),
    )?;

    Ok(Rows::new(frame, format!("{}.join({arguments})", rows.code)))
}
