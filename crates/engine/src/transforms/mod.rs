//! The transforms. Each reads datasets and writes datasets. A new one is a new file, and one line in the list below.

mod evaluate;
pub mod ports;
mod predict;
mod python;
mod query;
mod single;
mod split;
mod sql;
mod steps;
mod sync;
mod train;
mod train_auto;
mod train_estimator;
mod train_python;

use std::borrow::Cow;

use indexmap::IndexMap;
use polars::prelude::{DataFrame, LazyFrame, Schema};
use schemars::{JsonSchema, Schema as JsonSchemaValue, SchemaGenerator, json_schema};
use serde::de::Error as _;
use serde::{Deserialize, Deserializer, Serialize, Serializer};
use serde_json::{Map, Value, json};

pub use ports::{DATA, Port, Signature};
use single::Single;

use crate::expression::Context;
use crate::flow::{Duration, Files};
use crate::learning::{ModelManifest, ModelSpec};
use crate::ops::fields::{ByName, Named};
use crate::python::{Functions, Python};
use crate::{Refusal, shape};

/// Tables by port.
pub type Frames = IndexMap<String, LazyFrame>;

/// What a transform may use while it runs.
pub struct Reads<'a> {
    pub context: &'a Context,
    pub frames: Frames,
    pub models: IndexMap<String, Trained>,
    pub python: &'a dyn Python,
    /// What a logged model says about where it comes from.
    pub tags: IndexMap<String, String>,
}

/// A model that a transform reads.
#[derive(Clone)]
pub struct Trained {
    pub manifest: ModelManifest,
    pub metrics: IndexMap<String, f64>,
    /// Some of the rows that it learned from.
    pub sample: Option<DataFrame>,
}

/// What is known about the inputs before any row is read, for the static check.
pub struct Trial<'a> {
    pub context: &'a Context,
    /// Tables without rows that have the right columns.
    pub frames: Frames,
    /// The models that something is known about.
    pub models: IndexMap<String, ModelSpec>,
    /// Filled by a query: the schema before the first op and after each op.
    pub stages: Vec<Schema>,
    /// Without it, code of the project is not looked into.
    pub python: Option<&'a dyn Python>,
}

/// What an output will hold.
pub enum Known {
    Table(LazyFrame),
    Model(ModelSpec),
}

/// What a transform leaves in one of its outputs.
#[derive(Default)]
pub struct Outcome {
    pub frame: Option<LazyFrame>,
    pub model: Option<ModelManifest>,
    pub metrics: IndexMap<String, f64>,
    pub report: Option<Value>,
    /// Some of the rows that a model learned from.
    pub sample: Option<DataFrame>,
}

impl From<LazyFrame> for Outcome {
    fn from(frame: LazyFrame) -> Self {
        Self {
            frame: Some(frame),
            ..Self::default()
        }
    }
}

/// What every transform can do.
trait Work {
    fn signature(&self, wiring: &Wiring, functions: &Functions) -> Signature;

    /// What can be told wrong from the definition alone.
    fn problems(&self, _wiring: &Wiring) -> Vec<Refusal> {
        Vec::new()
    }

    /// Field and input port, for every place in the settings that names one.
    fn mentions(&self) -> Vec<(String, String)> {
        Vec::new()
    }

    /// The label column of a transform that trains a model.
    fn target(&self) -> Option<&str> {
        None
    }

    /// Where an error of the whole transform is shown.
    fn blamed(&self) -> &'static str {
        ""
    }

    /// Whether it waits until somebody asks for it, unless the definition says otherwise.
    fn patient(&self) -> bool {
        false
    }

    /// The Python code that stands in the definition itself. Writing it takes the scope for code.
    fn script(&self) -> Option<&str> {
        None
    }

    /// The functions of the project that it runs, by their references.
    fn functions(&self) -> Vec<&str> {
        Vec::new()
    }

    /// Changes the settings to what decides the outputs.
    fn definition(&self, _settings: &mut Map<String, Value>) {}

    /// Whether it is only a plan, so that what reads its outputs can read through it.
    fn is_plan(&self) -> bool {
        true
    }

    /// The plans of the outputs, by port.
    fn compile(&self, _wiring: &Wiring, _reads: &Reads<'_>) -> Result<Frames, Refusal> {
        Err(Refusal::new("It has to run, and cannot be read through"))
    }

    /// What each output will hold. An output that only a build can tell is left out.
    fn check(&self, wiring: &Wiring, trial: &mut Trial<'_>) -> Result<IndexMap<String, Known>, Refusal>;

    fn run(&self, wiring: &Wiring, reads: &Reads<'_>) -> Result<IndexMap<String, Outcome>, Refusal> {
        Ok(self
            .compile(wiring, reads)?
            .into_iter()
            .map(|(port, frame)| (port, frame.into()))
            .collect())
    }

    /// The lines of the transform as an exported Python step. `None` when it cannot be exported.
    fn body(&self, _wiring: &Wiring, _context: &Context) -> Result<Option<Vec<String>>, Refusal> {
        Ok(None)
    }
}

macro_rules! transforms {
    ($($tag:literal => $name:ident($module:ident::$type:ident)),+ $(,)?) => {
        /// What a transform does. The field `type` says which one it is.
        #[derive(Clone, Debug)]
        #[expect(clippy::large_enum_variant, reason = "a project has a few hundred of them at most")]
        pub enum Task {
            /// An op as a transform of its own.
            Single(Single),
            $($name(Box<$module::$type>),)+
        }

        impl Task {
            fn work(&self) -> &dyn Work {
                match self {
                    Self::Single(work) => work,
                    $(Self::$name(work) => &**work,)+
                }
            }

            pub fn tag(&self) -> &'static str {
                match self {
                    Self::Single(single) => single.tag(),
                    $(Self::$name(_) => $tag,)+
                }
            }

            fn settings(&self) -> Value {
                match self {
                    Self::Single(single) => Value::Object(single.settings().clone()),
                    $(Self::$name(work) => serde_json::to_value(work).unwrap_or_default(),)+
                }
            }

            fn parse(tag: &str, settings: Map<String, Value>, wiring: &Wiring) -> Result<Self, Refusal> {
                match tag {
                    $($tag => serde_path_to_error::deserialize(Value::Object(settings))
                        .map(|work| Self::$name(Box::new(work)))
                        .map_err(|error| Refusal::new(error.inner().to_string()).at(error.path().to_string())),)+
                    _ => Single::parse(tag, settings, wiring).map(Self::Single),
                }
            }

            fn schemas(generator: &mut SchemaGenerator) -> Vec<JsonSchemaValue> {
                let mut members = Single::schemas(generator);
                $(
                    let settings = $module::$type::json_schema(generator);
                    members.push(member($tag, concat!(stringify!($name), "Transform"), &settings, generator));
                )+

                members
            }
        }
    };
}

transforms! {
    "query" => Query(query::Query),
    "sql" => Sql(sql::Sql),
    "python" => Python(python::PythonStep),
    "split" => Split(split::Split),
    "sync" => Sync(sync::Sync),
    "train" => Train(train_estimator::Train),
    "train_auto" => TrainAuto(train_auto::TrainAuto),
    "train_python" => TrainPython(train_python::TrainPython),
    "predict" => Predict(predict::Predict),
    "evaluate" => Evaluate(evaluate::Evaluate),
}

/// What a transform reads and writes.
#[derive(Clone, Debug, Default, Serialize, Deserialize, JsonSchema)]
pub struct Wiring {
    /// Port to the dataset it reads.
    #[serde(default)]
    #[schemars(with = "ByName<Named>")]
    pub inputs: IndexMap<String, String>,
    /// Port to the dataset it writes.
    #[schemars(with = "ByName<Named>", extend("minProperties" = 1))]
    pub outputs: IndexMap<String, String>,
}

/// What every transform has besides its task. None of it changes what the outputs hold.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
#[serde(default)]
pub struct Shared {
    /// Markdown, shown on the canvas and in search.
    pub description: String,
    /// Draws a frame around the nodes that share it.
    pub group: Option<String>,
    /// `explicit` runs the transform only when it or one of its outputs is a build target.
    pub rebuild: Option<Rebuild>,
    /// `false` leaves the transform out of every build. What it wrote before stays.
    pub enabled: bool,
    /// Worker pool to run on.
    pub pool: String,
    /// Maximum run time, such as `30m`.
    pub timeout: Option<Duration>,
    /// Extra attempts after an infrastructure failure.
    pub retries: u32,
}

impl Default for Shared {
    fn default() -> Self {
        Self {
            description: String::new(),
            group: None,
            rebuild: None,
            enabled: true,
            pool: "default".to_owned(),
            timeout: None,
            retries: 2,
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "snake_case")]
pub enum Rebuild {
    Auto,
    Explicit,
}

/// One transform: what it does, what it reads and writes, and how it runs.
#[derive(Clone, Debug)]
pub struct Transform {
    pub task: Task,
    pub wiring: Wiring,
    pub shared: Shared,
}

const SHARED: [&str; 7] = [
    "description",
    "group",
    "rebuild",
    "enabled",
    "pool",
    "timeout",
    "retries",
];

impl Transform {
    pub fn parse(value: &Value) -> Result<Self, Refusal> {
        let Value::Object(entries) = value else {
            return Err(Refusal::new("Say what this is: a transform needs `type`"));
        };
        let (mut settings, mut wiring, mut shared) = (Map::new(), Map::new(), Map::new());
        let mut tag = String::new();

        for (key, value) in entries.clone() {
            match key.as_str() {
                "type" => value.as_str().unwrap_or_default().clone_into(&mut tag),
                "inputs" | "outputs" => _ = wiring.insert(key, value),
                known if SHARED.contains(&known) => _ = shared.insert(key, value),
                _ => _ = settings.insert(key, value),
            }
        }

        let refused = |error: serde_json::Error| Refusal::new(error.to_string());
        let wiring = serde_json::from_value(Value::Object(wiring)).map_err(refused)?;
        let shared = serde_json::from_value(Value::Object(shared)).map_err(refused)?;

        Ok(Self {
            task: Task::parse(&tag, settings, &wiring)?,
            wiring,
            shared,
        })
    }

    pub fn tag(&self) -> &'static str {
        self.task.tag()
    }

    pub const fn inputs(&self) -> &IndexMap<String, String> {
        &self.wiring.inputs
    }

    pub const fn outputs(&self) -> &IndexMap<String, String> {
        &self.wiring.outputs
    }

    pub fn explicit(&self) -> bool {
        self.shared
            .rebuild
            .map_or_else(|| self.task.work().patient(), |rebuild| rebuild == Rebuild::Explicit)
    }

    /// The fields that decide the outputs. Editing any other one rebuilds nothing.
    pub fn definition(&self) -> Map<String, Value> {
        let mut found = Map::new();

        if let Value::Object(settings) = self.task.settings() {
            found.extend(settings);
        }

        found.insert("type".to_owned(), self.tag().into());
        found.insert("inputs".to_owned(), json!(self.wiring.inputs));
        found.insert("outputs".to_owned(), json!(self.wiring.outputs));
        self.task.work().definition(&mut found);

        found
    }

    pub fn signature(&self, functions: &Functions) -> Signature {
        self.task.work().signature(&self.wiring, functions)
    }

    pub fn problems(&self) -> Vec<Refusal> {
        self.task.work().problems(&self.wiring)
    }

    pub fn mentions(&self) -> Vec<(String, String)> {
        self.task.work().mentions()
    }

    pub fn blamed(&self) -> &'static str {
        self.task.work().blamed()
    }

    pub fn target(&self) -> Option<&str> {
        self.task.work().target()
    }

    pub fn script(&self) -> Option<&str> {
        self.task.work().script()
    }

    /// A hash of the Python code that it runs. Empty when it runs none.
    pub fn code_hash(&self, files: &Files) -> String {
        let work = self.task.work();

        crate::python::code_hash(files, work.script(), &work.functions())
    }

    pub fn is_plan(&self) -> bool {
        self.task.work().is_plan()
    }

    pub fn compile(&self, reads: &Reads<'_>) -> Result<Frames, Refusal> {
        self.task.work().compile(&self.wiring, reads)
    }

    pub fn check(&self, trial: &mut Trial<'_>) -> Result<IndexMap<String, Known>, Refusal> {
        self.task.work().check(&self.wiring, trial)
    }

    pub fn run(&self, reads: &Reads<'_>) -> Result<IndexMap<String, Outcome>, Refusal> {
        self.task.work().run(&self.wiring, reads)
    }

    /// The transform as Polars code. The result is a valid Python step: its arguments are the input ports.
    pub fn export(&self, name: &str, context: &Context) -> Result<String, Refusal> {
        let body = self.task.work().body(&self.wiring, context)?.ok_or_else(|| {
            Refusal::new(format!(
                "{name} is a {} transform. Only transforms of rows without code of their own export to code",
                self.tag()
            ))
        })?;
        let arguments: Vec<_> = self
            .inputs()
            .keys()
            .map(|port| format!("{port}: pl.LazyFrame"))
            .collect();
        let mut lines = Vec::new();
        let mut returned = "pl.LazyFrame";

        // A function names several results with the fields of a TypedDict.
        if self.outputs().len() > 1 {
            lines.extend(["from typing import TypedDict".to_owned(), String::new()]);
            returned = "Outputs";
        }

        if body.iter().any(|line| line.contains("ds.")) {
            lines.push("import datenstrecke as ds".to_owned());
        }

        lines.extend(["import polars as pl".to_owned(), String::new(), String::new()]);

        if self.outputs().len() > 1 {
            lines.push("class Outputs(TypedDict):".to_owned());
            lines.extend(self.outputs().keys().map(|port| format!("    {port}: pl.LazyFrame")));
            lines.extend([String::new(), String::new()]);
        }

        lines.push(format!("def {name}({}) -> {returned}:", arguments.join(", ")));
        lines.extend(body);
        lines.push(String::new());

        Ok(lines.join("\n"))
    }
}

impl Serialize for Transform {
    fn serialize<S: Serializer>(&self, serializer: S) -> Result<S::Ok, S::Error> {
        #[derive(Serialize)]
        struct Whole<'a> {
            r#type: &'static str,
            #[serde(flatten)]
            shared: &'a Shared,
            #[serde(flatten)]
            wiring: &'a Wiring,
            #[serde(flatten)]
            settings: Value,
        }

        Whole {
            r#type: self.tag(),
            shared: &self.shared,
            wiring: &self.wiring,
            settings: self.task.settings(),
        }
        .serialize(serializer)
    }
}

impl<'de> Deserialize<'de> for Transform {
    fn deserialize<D: Deserializer<'de>>(deserializer: D) -> Result<Self, D::Error> {
        Self::parse(&Value::deserialize(deserializer)?).map_err(D::Error::custom)
    }
}

impl JsonSchema for Transform {
    fn schema_name() -> Cow<'static, str> {
        "Transform".into()
    }

    fn json_schema(generator: &mut SchemaGenerator) -> JsonSchemaValue {
        shape::family(shape::Chosen::Type, Task::schemas(generator))
    }
}

/// The definition of one type of transform: its settings between the fields that all types have.
fn member(
    tag: &'static str,
    name: &'static str,
    settings: &JsonSchemaValue,
    generator: &mut SchemaGenerator,
) -> JsonSchemaValue {
    let mut properties = Map::from_iter([(
        "type".to_owned(),
        json!({ "type": "string", "const": tag, "default": tag }),
    )]);
    let mut required = Vec::new();

    for part in [
        Shared::json_schema(generator),
        Wiring::json_schema(generator),
        settings.clone(),
    ] {
        if let Some(Value::Object(own)) = part.get("properties") {
            properties.extend(own.clone());
        }

        if let Some(Value::Array(own)) = part.get("required") {
            required.extend(own.clone());
        }
    }

    let description = settings.get("description").cloned().unwrap_or_default();
    let definition = json!({
        "title": name, "description": description, "type": "object",
        "properties": properties, "required": required, "additionalProperties": false,
    });
    generator.definitions_mut().insert(name.to_owned(), definition);

    json_schema!({ "$ref": format!("#/$defs/{name}") })
}
