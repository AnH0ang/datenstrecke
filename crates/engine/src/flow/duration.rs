use std::borrow::Cow;

use jiff::{SignedDuration, Span};
use schemars::{JsonSchema, Schema, SchemaGenerator, json_schema};
use serde::{Deserialize, Serialize};

/// A time such as `30m`, `12h` or `2d`.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(try_from = "String", into = "String")]
pub struct Duration {
    text: String,
    seconds: i64,
}

impl Duration {
    pub const fn seconds(&self) -> i64 {
        self.seconds
    }

    pub const fn time(&self) -> SignedDuration {
        SignedDuration::from_secs(self.seconds)
    }

    pub fn span(&self) -> Span {
        Span::new().seconds(self.seconds)
    }
}

impl TryFrom<String> for Duration {
    type Error = String;

    fn try_from(text: String) -> Result<Self, Self::Error> {
        let refused = || format!("{text} is no duration. Write a number and s, m, h, d or w, such as 30m");
        let (count, unit) = text
            .split_at_checked(text.len().saturating_sub(1))
            .ok_or_else(refused)?;
        let unit = match unit {
            "s" => 1,
            "m" => 60,
            "h" => 3_600,
            "d" => 86_400,
            "w" => 604_800,
            _ => return Err(refused()),
        };
        let seconds = count
            .parse::<i64>()
            .ok()
            .filter(|count| *count > 0)
            .and_then(|count| count.checked_mul(unit));

        Ok(Self {
            seconds: seconds.ok_or_else(refused)?,
            text,
        })
    }
}

impl From<Duration> for String {
    fn from(duration: Duration) -> Self {
        duration.text
    }
}

impl std::fmt::Display for Duration {
    fn fmt(&self, formatter: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        formatter.write_str(&self.text)
    }
}

impl JsonSchema for Duration {
    fn inline_schema() -> bool {
        true
    }

    fn schema_name() -> Cow<'static, str> {
        "Duration".into()
    }

    fn json_schema(_: &mut SchemaGenerator) -> Schema {
        json_schema!({ "type": "string", "pattern": "^[1-9][0-9]*[smhdw]$" })
    }
}
