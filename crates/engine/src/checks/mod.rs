//! The checks of a dataset. A new check is a new file, and one line in the list below.

mod accepted_values;
mod approval;
mod drift;
mod expr;
mod freshness;
mod metric;
mod not_null;
mod row_count;
mod schema;
mod share;
mod unique;

use std::borrow::Cow;
use std::collections::HashMap;

use indexmap::IndexMap;
use polars::prelude::*;
use schemars::{JsonSchema, Schema as JsonSchemaValue, SchemaGenerator};
use serde::de::Error as _;
use serde::{Deserialize, Deserializer, Serialize, Serializer};
use serde_json::{Map, Value};

use crate::expression::Context;
use crate::hashing::digest;
use crate::{Refusal, shape};

/// What a check looks at: the new snapshot and, where it compares, a reference.
pub struct Subject<'a> {
    pub frame: LazyFrame,
    pub context: &'a Context,
    pub metrics: &'a IndexMap<String, f64>,
    /// Of the snapshot that is current now.
    pub current_metrics: &'a IndexMap<String, f64>,
    pub references: &'a HashMap<String, LazyFrame>,
    pub approved: bool,
}

/// What the one aggregation of all checks found out for a check, by name.
pub type Found = IndexMap<String, AnyValue<'static>>;

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Status {
    Passed,
    Failed,
    Waiting,
}

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "snake_case")]
pub enum Severity {
    #[default]
    Error,
    Warn,
}

#[derive(Clone, Debug, PartialEq)]
pub struct Verdict {
    pub status: Status,
    pub detail: String,
    pub value: Option<f64>,
}

impl Verdict {
    fn new(status: Status, detail: impl Into<String>) -> Self {
        Self {
            status,
            detail: detail.into(),
            value: None,
        }
    }

    fn passed(detail: impl Into<String>) -> Self {
        Self::new(Status::Passed, detail)
    }

    fn failed(detail: impl Into<String>) -> Self {
        Self::new(Status::Failed, detail)
    }

    fn of(passed: bool, detail: impl Into<String>) -> Self {
        Self::new(if passed { Status::Passed } else { Status::Failed }, detail)
    }

    fn with(self, value: f64) -> Self {
        Self {
            value: Some(value),
            ..self
        }
    }
}

/// The result of a check on one snapshot.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct CheckResult {
    /// The dataset that was checked.
    #[serde(default)]
    pub node: String,
    pub key: String,
    pub index: usize,
    #[serde(rename = "type")]
    pub kind: String,
    pub label: String,
    pub severity: Severity,
    pub status: Status,
    #[serde(default)]
    pub detail: String,
    #[serde(default)]
    pub value: Option<f64>,
}

impl CheckResult {
    pub fn blocks(&self) -> bool {
        self.status == Status::Failed && self.severity == Severity::Error
    }
}

/// What every check can do.
trait Rule {
    /// What the check compares with: a dataset, or `previous` for the snapshot before.
    fn reference(&self) -> Option<&str> {
        None
    }

    /// What else decides the result, besides the definition and the reference.
    fn salt(&self, _context: &Context) -> Option<String> {
        None
    }

    /// A boolean SQL expression per row. The aggregation finds it as the column `computed`.
    fn rule(&self, _context: &Context) -> Result<Option<String>, Refusal> {
        Ok(None)
    }

    /// Expressions for the one aggregation that all checks of a dataset share.
    fn aggregate(&self, _computed: &str) -> Vec<(String, Expr)> {
        Vec::new()
    }

    fn verdict(&self, found: &Found, subject: &Subject<'_>) -> Result<Verdict, Refusal>;

    /// The rows that break the check, where single rows can.
    fn violations(&self, _frame: LazyFrame, _context: &Context) -> Result<Option<LazyFrame>, Refusal> {
        Ok(None)
    }

    /// What does not fit together in the definition.
    fn problem(&self) -> Option<Refusal> {
        None
    }
}

macro_rules! checks {
    ($($tag:literal => $name:ident($module:ident::$type:ident)),+ $(,)?) => {
        /// What a check asks for. Its key in YAML says which one it is.
        #[derive(Clone, Debug, Serialize, Deserialize)]
        pub enum Assertion {
            $(#[serde(rename = $tag)] $name($module::$type),)+
        }

        impl Assertion {
            fn rule(&self) -> &dyn Rule {
                match self { $(Self::$name(rule) => rule,)+ }
            }

            pub fn tag(&self) -> &'static str {
                match self { $(Self::$name(_) => $tag,)+ }
            }

            fn schemas(generator: &mut SchemaGenerator) -> Vec<JsonSchemaValue> {
                vec![$(shape::member::<Shared, $module::$type>($tag, concat!(stringify!($name), "Check"), generator),)+]
            }
        }
    };
}

checks! {
    "accepted_values" => AcceptedValues(accepted_values::AcceptedValues),
    "approval" => Approval(approval::Approval),
    "drift" => Drift(drift::Drift),
    "expr" => Expr(expr::Expression),
    "freshness" => Freshness(freshness::Freshness),
    "metric" => Metric(metric::Metric),
    "not_null" => NotNull(not_null::NotNull),
    "row_count" => RowCount(row_count::RowCount),
    "schema" => Schema(schema::Contract),
    "share" => Share(share::Share),
    "unique" => Unique(unique::Unique),
}

/// An assertion on a new snapshot.
#[derive(Clone, Debug)]
pub struct Check {
    pub assertion: Assertion,
    pub severity: Severity,
}

#[derive(Default, Deserialize, JsonSchema)]
#[serde(default)]
struct Shared {
    /// `warn` reports a failure, and lets the snapshot pass.
    severity: Severity,
}

impl Check {
    pub fn tag(&self) -> &'static str {
        self.assertion.tag()
    }

    pub fn is_metric(&self) -> bool {
        matches!(self.assertion, Assertion::Metric(_))
    }

    /// The check in one line.
    pub fn label(&self) -> String {
        let value = serde_json::to_value(&self.assertion).unwrap_or_default()[self.tag()].take();

        format!(
            "{}: {}",
            self.tag(),
            value.as_str().map_or_else(|| spaced(&value), str::to_owned)
        )
    }

    /// Identifies a result. A changed bound, variable or reference makes a new key.
    pub fn key(&self, context: &Context, reference: &str) -> Result<String, Refusal> {
        let definition = context.resolve(&serde_json::to_value(self).unwrap_or_default())?;
        let salt = self.assertion.rule().salt(context).unwrap_or_default();

        Ok(digest(&format!("{definition}|{reference}|{salt}"), 8))
    }

    pub fn reference(&self) -> Option<&str> {
        self.assertion.rule().reference()
    }

    pub fn rule(&self, context: &Context) -> Result<Option<String>, Refusal> {
        self.assertion.rule().rule(context)
    }

    pub fn aggregate(&self, computed: &str) -> Vec<(String, Expr)> {
        self.assertion.rule().aggregate(computed)
    }

    pub fn verdict(&self, found: &Found, subject: &Subject<'_>) -> Result<Verdict, Refusal> {
        self.assertion.rule().verdict(found, subject)
    }

    pub fn violations(&self, frame: LazyFrame, context: &Context) -> Result<Option<LazyFrame>, Refusal> {
        self.assertion.rule().violations(frame, context)
    }

    pub fn problem(&self) -> Option<Refusal> {
        self.assertion.rule().problem().map(|error| {
            let field = if error.field.is_empty() {
                self.tag().to_owned()
            } else {
                format!("{}.{}", self.tag(), error.field)
            };
            error.at(field)
        })
    }
}

impl JsonSchema for Check {
    fn schema_name() -> Cow<'static, str> {
        "Check".into()
    }

    fn json_schema(generator: &mut SchemaGenerator) -> JsonSchemaValue {
        shape::family(shape::Chosen::Key, Assertion::schemas(generator))
    }
}

impl<'de> Deserialize<'de> for Check {
    fn deserialize<D: Deserializer<'de>>(deserializer: D) -> Result<Self, D::Error> {
        let mut entries = Map::deserialize(deserializer)?;
        let severity = entries
            .remove("severity")
            .map(serde_json::from_value)
            .transpose()
            .map_err(D::Error::custom)?;
        let assertion = serde_json::from_value(Value::Object(entries)).map_err(D::Error::custom)?;

        Ok(Self {
            assertion,
            severity: severity.unwrap_or_default(),
        })
    }
}

impl Serialize for Check {
    fn serialize<S: Serializer>(&self, serializer: S) -> Result<S::Ok, S::Error> {
        #[derive(Serialize)]
        struct Whole<'a> {
            severity: Severity,
            #[serde(flatten)]
            assertion: &'a Assertion,
        }

        Whole {
            severity: self.severity,
            assertion: &self.assertion,
        }
        .serialize(serializer)
    }
}

/// JSON with a blank after each comma and colon, which is easier to read in one line.
fn spaced(value: &Value) -> String {
    match value {
        Value::Array(items) => format!("[{}]", items.iter().map(spaced).collect::<Vec<_>>().join(", ")),
        Value::Object(entries) => {
            let entries: Vec<_> = entries
                .iter()
                .map(|(key, value)| format!("\"{key}\": {}", spaced(value)))
                .collect();

            format!("{{{}}}", entries.join(", "))
        }
        other => other.to_string(),
    }
}

/// A number that the aggregation found. A dataset without rows gives none.
fn number(found: &Found, name: &str) -> Option<f64> {
    found.get(name).and_then(AnyValue::extract)
}

fn count(found: &Found, name: &str) -> i64 {
    found.get(name).and_then(AnyValue::extract).unwrap_or_default()
}

/// A count as the value of a verdict.
#[expect(clippy::cast_precision_loss, reason = "nobody reads the last digit of so many rows")]
const fn float(count: i64) -> f64 {
    count as f64
}
