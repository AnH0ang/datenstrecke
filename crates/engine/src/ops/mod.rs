//! The steps of a query. A new op is a new file, and one line in the list below.

mod across;
mod bin;
mod case;
mod cast;
mod clean_text;
mod clip;
mod concat;
mod date_diff;
mod date_parts;
mod distance;
mod drop;
mod drop_nulls;
mod explode;
mod extract;
pub mod fields;
mod fill_null;
mod filter;
mod group_by;
mod hash;
mod join;
mod join_area;
mod join_asof;
mod join_fuzzy;
mod join_near;
pub mod kit;
mod limit;
mod map_values;
mod mask;
mod order;
mod outliers;
mod pairs;
mod parse_dates;
mod pick;
mod pivot;
mod rename;
mod replace;
mod round;
mod sample;
mod scale;
mod select;
mod sort;
mod split_column;
mod top;
mod transpose;
mod unique;
mod unpack;
mod unpivot;
mod window;
mod with_columns;

pub use concat::Concat;
pub use group_by::GroupBy;
pub use join::Join;
pub use join_area::JoinArea;
pub use join_asof::JoinAsof;
pub use join_fuzzy::JoinFuzzy;
pub use join_near::JoinNear;
pub use pivot::Pivot;
pub use sample::Sample;
pub use top::Top;
pub use transpose::Transpose;
pub use unique::Unique;
pub use unpivot::Unpivot;
pub use window::Window;

use std::borrow::Cow;

pub use fill_null::literal;
use indexmap::IndexMap;
pub use kit::Kit;
use schemars::{JsonSchema, Schema, SchemaGenerator};
use serde::de::Error as _;
use serde::{Deserialize, Deserializer, Serialize, Serializer};
use serde_json::{Map, Value};

use crate::trace::Rows;
use crate::{Refusal, shape};

/// What every op can do. Most of them only build the next rows.
trait Step {
    fn build(&self, rows: Rows, kit: &Kit<'_>) -> Result<Rows, Refusal>;

    /// The rows that the op leaves out, by the output port that gets them.
    fn aside(&self, _rows: &Rows, _kit: &Kit<'_>) -> Result<IndexMap<String, Rows>, Refusal> {
        Ok(IndexMap::new())
    }

    /// The inputs that the op reads besides `data`, by the field that names them.
    fn reads(&self) -> Vec<&str> {
        Vec::new()
    }

    /// The output ports that the op writes besides `data`.
    fn writes(&self) -> Vec<&str> {
        Vec::new()
    }

    /// Whether the columns of the result are known before the data is read.
    fn settled(&self) -> bool {
        true
    }

    /// What does not fit together in the settings.
    fn problem(&self) -> Option<Refusal> {
        None
    }

    /// Every SQL expression by its place in the op, so that an error is shown on its line.
    fn expressions(&self) -> Vec<(String, String)> {
        Vec::new()
    }
}

macro_rules! ops {
    ($($name:ident => $module:ident::$type:ident),+ $(,)?) => {
        /// What an op does. Its key in YAML says which one it is.
        #[derive(Clone, Debug, Serialize, Deserialize)]
        #[serde(rename_all = "snake_case")]
        pub enum Operation {
            $($name($module::$type),)+
        }

        impl Operation {
            /// The keys that select an op.
            pub const TAGS: &[&str] = &[$(stringify!($module),)+];

            fn step(&self) -> &dyn Step {
                match self { $(Self::$name(step) => step,)+ }
            }

            pub fn tag(&self) -> &'static str {
                match self { $(Self::$name(_) => stringify!($module),)+ }
            }

            /// The definition of each op: its key, and what every op has.
            fn schemas(generator: &mut SchemaGenerator) -> Vec<Schema> {
                vec![$(shape::member::<Shown, $module::$type>(
                    stringify!($module), concat!(stringify!($name), "Op"), generator,
                ),)+]
            }
        }
    };
}

ops! {
    Across => across::Across,
    Bin => bin::Bin,
    Case => case::Case,
    Cast => cast::Cast,
    CleanText => clean_text::CleanText,
    Clip => clip::Clip,
    Concat => concat::Concat,
    DateDiff => date_diff::DateDiff,
    DateParts => date_parts::DateParts,
    Distance => distance::Distance,
    Drop => drop::Drop,
    DropNulls => drop_nulls::DropNulls,
    Explode => explode::Explode,
    Extract => extract::Extract,
    FillNull => fill_null::FillNull,
    Filter => filter::Filter,
    GroupBy => group_by::GroupBy,
    Hash => hash::Hash,
    Join => join::Join,
    JoinArea => join_area::JoinArea,
    JoinAsof => join_asof::JoinAsof,
    JoinFuzzy => join_fuzzy::JoinFuzzy,
    JoinNear => join_near::JoinNear,
    Limit => limit::Limit,
    MapValues => map_values::MapValues,
    Mask => mask::Mask,
    Outliers => outliers::Outliers,
    ParseDates => parse_dates::ParseDates,
    Pivot => pivot::Pivot,
    Rename => rename::Rename,
    Replace => replace::Replace,
    Round => round::Round,
    Sample => sample::Sample,
    Scale => scale::Scale,
    Select => select::Select,
    Sort => sort::Sort,
    SplitColumn => split_column::SplitColumn,
    Top => top::Top,
    Transpose => transpose::Transpose,
    Unique => unique::Unique,
    Unpack => unpack::Unpack,
    Unpivot => unpivot::Unpivot,
    Window => window::Window,
    WithColumns => with_columns::WithColumns,
}

/// One step of a query, with what is only shown beside it.
#[derive(Clone, Debug)]
pub struct Op {
    pub operation: Operation,
    /// `false` leaves the step out, as if it were not there.
    pub enabled: bool,
    pub comment: String,
    pub color: Option<Color>,
    /// Steps in a row with the same group are shown under its name.
    pub group: Option<String>,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "snake_case")]
pub enum Color {
    Yellow,
    Blue,
    Green,
    Pink,
}

/// What every op has.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
#[serde(default)]
struct Shown {
    /// `false` leaves the step out, as if it were not there.
    #[serde(skip_serializing_if = "Clone::clone")]
    #[schemars(extend("default" = true))]
    enabled: bool,
    /// What the step is for.
    #[serde(skip_serializing_if = "String::is_empty")]
    comment: String,
    /// Marks the step in the query builder.
    #[serde(skip_serializing_if = "Option::is_none")]
    color: Option<Color>,
    /// Steps in a row with the same group are shown under its name.
    #[serde(skip_serializing_if = "Option::is_none")]
    group: Option<String>,
}

impl Default for Shown {
    fn default() -> Self {
        Self {
            enabled: true,
            comment: String::new(),
            color: None,
            group: None,
        }
    }
}

impl JsonSchema for Op {
    fn schema_name() -> Cow<'static, str> {
        "Op".into()
    }

    fn json_schema(generator: &mut SchemaGenerator) -> Schema {
        shape::family(shape::Chosen::Key, Operation::schemas(generator))
    }
}

impl<'de> Deserialize<'de> for Op {
    fn deserialize<D: Deserializer<'de>>(deserializer: D) -> Result<Self, D::Error> {
        Self::parse(&Value::deserialize(deserializer)?).map_err(D::Error::custom)
    }
}

impl Serialize for Op {
    fn serialize<S: Serializer>(&self, serializer: S) -> Result<S::Ok, S::Error> {
        #[derive(Serialize)]
        struct Whole<'a> {
            #[serde(flatten)]
            shown: Shown,
            #[serde(flatten)]
            operation: &'a Operation,
        }

        let shown = Shown {
            enabled: self.enabled,
            comment: self.comment.clone(),
            color: self.color,
            group: self.group.clone(),
        };

        Whole {
            shown,
            operation: &self.operation,
        }
        .serialize(serializer)
    }
}

impl Op {
    const SHOWN: [&str; 4] = ["enabled", "comment", "color", "group"];

    pub fn parse(value: &Value) -> Result<Self, Refusal> {
        let Value::Object(entries) = value else {
            return Err(Refusal::new("Say what this is: an op needs one key"));
        };
        let (shown, own): (Map<_, _>, Map<_, _>) = entries
            .clone()
            .into_iter()
            .partition(|(key, _)| Self::SHOWN.contains(&key.as_str()));
        let tag = own
            .keys()
            .next()
            .cloned()
            .ok_or_else(|| Refusal::new("Say what this is: an op needs one key"))?;

        if !Operation::TAGS.contains(&tag.as_str()) {
            return Err(Refusal::new(format!(
                "Unknown type {tag}. Use one of: {}",
                Operation::TAGS.join(", ")
            )));
        }

        if let Some(second) = own.keys().nth(1) {
            return Err(Refusal::new(format!("Unknown field {second}")).at(second));
        }

        let operation = serde_path_to_error::deserialize(Value::Object(own))
            .map_err(|error| Refusal::new(error.inner().to_string()).at(error.path().to_string()))?;
        let Shown {
            enabled,
            comment,
            color,
            group,
        } = serde_json::from_value(Value::Object(shown)).map_err(|error| Refusal::new(error.to_string()))?;

        Ok(Self {
            operation,
            enabled,
            comment,
            color,
            group,
        })
    }

    pub fn apply(&self, rows: Rows, kit: &Kit<'_>) -> Result<Rows, Refusal> {
        self.operation.step().build(rows, kit)
    }

    /// What the other outputs get. A disabled op leaves no rows out, so they are empty.
    pub fn aside(&self, rows: &Rows, kit: &Kit<'_>) -> Result<IndexMap<String, Rows>, Refusal> {
        if self.writes().is_empty() {
            return Ok(IndexMap::new());
        }

        let mut found = self.operation.step().aside(rows, kit)?;

        if !self.enabled {
            for rows in found.values_mut() {
                *rows = rows.clone().call("clear", "", |frame| frame.limit(0));
            }
        }

        Ok(found)
    }

    pub fn expressions(&self) -> Vec<(String, String)> {
        self.operation.step().expressions()
    }

    pub fn tag(&self) -> &'static str {
        self.operation.tag()
    }

    /// The inputs that the op reads besides `data`.
    pub fn reads(&self) -> Vec<&str> {
        self.operation.step().reads()
    }

    /// The output ports that the op writes besides `data`.
    pub fn writes(&self) -> Vec<&str> {
        self.operation.step().writes()
    }

    /// Whether the columns of the result are known before the data is read.
    pub fn settled(&self) -> bool {
        self.operation.step().settled()
    }

    pub fn problem(&self) -> Option<Refusal> {
        self.operation.step().problem()
    }

    /// The settings alone, without what is only shown beside them.
    pub fn settings(&self) -> Value {
        serde_json::to_value(&self.operation).unwrap_or_default()
    }
}
