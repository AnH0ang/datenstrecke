use indexmap::IndexMap;
use schemars::{JsonSchema, Schema, SchemaGenerator};
use serde_json::{Map, Value, json};

use super::ports::{DATA, OTHER, Port, Signature};
use super::steps::{self, Placed};
use super::{Frames, Known, Reads, Trial, Wiring, Work, member};
use crate::Refusal;
use crate::expression::Context;
use crate::flow::Holds;
use crate::ops::fields::{Condition, Order};
use crate::ops::{self, Op};
use crate::python::Functions;

/// An op as a transform of its own.
///
/// It has the name and the settings of the op. Where the op names a port, the transform has the port itself.
#[derive(Clone, Debug)]
pub struct Single {
    kind: &'static Kind,
    settings: Map<String, Value>,
    op: Op,
}

#[derive(Debug)]
struct Kind {
    tag: &'static str,
    name: &'static str,
    /// The settings that stand in the file.
    settings: fn(&mut SchemaGenerator) -> Schema,
    /// Where the whole value of the op stands, for one that has no settings by name.
    only: Option<&'static str>,
    reads: Other,
    /// Outputs for rows that the op leaves out: the port, and the setting of the op that names it. Naming one in the
    /// outputs is what writes them.
    spare: &'static [(&'static str, &'static str)],
}

/// Where the setting `with` of the op comes from.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Other {
    None,
    /// The input `other`.
    One,
    /// Every input but `data`.
    All,
}

/// Keeps the rows that meet a condition. The others can go to an output of their own.
#[derive(JsonSchema)]
#[expect(dead_code, reason = "only its shape is needed")]
struct Filter {
    /// Keeps the rows for which this is true.
    #[schemars(with = "Condition")]
    r#where: String,
}

/// Orders the rows.
#[derive(JsonSchema)]
#[expect(dead_code, reason = "only its shape is needed")]
struct Sort {
    /// Terms such as `spend DESC NULLS LAST`.
    #[schemars(with = "Order")]
    order: Vec<String>,
}

/// Keeps the first rows, in the order that they have in the input.
#[derive(JsonSchema)]
#[expect(dead_code, reason = "only its shape is needed")]
struct Limit {
    /// Number of rows to keep from the top.
    rows: u32,
}

const NOTHING: &[(&str, &str)] = &[];

macro_rules! kinds {
    ($($tag:literal $name:ident($settings:ty) $(only $only:literal)? $(reads $reads:ident)? $(spare $spare:expr)?;)+) => {
        static KINDS: &[Kind] = &[$(
            Kind {
                tag: $tag,
                name: concat!(stringify!($name), "Transform"),
                settings: <$settings>::json_schema,
                only: kinds!(@only $($only)?),
                reads: kinds!(@reads $($reads)?),
                spare: kinds!(@spare $($spare)?),
            },
        )+];
    };
    (@only) => { None };
    (@only $only:literal) => { Some($only) };
    (@reads) => { Other::None };
    (@reads $reads:ident) => { Other::$reads };
    (@spare) => { NOTHING };
    (@spare $spare:expr) => { $spare };
}

kinds! {
    "concat" Concat(ops::Concat) reads All;
    "filter" Filter(Filter) only "where" spare &[("rest", "rest")];
    "group_by" GroupBy(ops::GroupBy);
    "join" Join(ops::Join) reads One spare &[("unmatched", "unmatched"), ("unmatched_other", "unmatched_with")];
    "join_area" JoinArea(ops::JoinArea) reads One;
    "join_asof" JoinAsof(ops::JoinAsof) reads One;
    "join_fuzzy" JoinFuzzy(ops::JoinFuzzy) reads One;
    "join_near" JoinNear(ops::JoinNear) reads One;
    "limit" Limit(Limit) only "rows";
    "pivot" Pivot(ops::Pivot);
    "sample" Sample(ops::Sample);
    "sort" Sort(Sort) only "order";
    "top" Top(ops::Top);
    "transpose" Transpose(ops::Transpose);
    "unique" Unique(ops::Unique);
    "unpivot" Unpivot(ops::Unpivot);
    "window" Window(ops::Window);
}

impl Kind {
    /// The settings in the file as the ones of the op.
    fn settings_of_op(&self, own: &Map<String, Value>, wiring: &Wiring) -> Value {
        let mut spare = self
            .spare
            .iter()
            .filter(|(port, _)| wiring.outputs.contains_key(*port))
            .peekable();

        if let Some(only) = self.only {
            let value = own.get(only).cloned().unwrap_or_default();

            return match spare.next() {
                Some((port, setting)) => json!({ only: value, *setting: port }),
                None => value,
            };
        }

        let mut settings = own.clone();
        settings.extend(spare.map(|(port, setting)| ((*setting).to_owned(), (*port).into())));

        match self.reads {
            Other::None => {}
            Other::One => _ = settings.insert("with".to_owned(), OTHER.into()),
            Other::All => {
                let others: Vec<_> = wiring.inputs.keys().filter(|port| *port != DATA).cloned().collect();
                settings.insert("with".to_owned(), others.into());
            }
        }

        Value::Object(settings)
    }
}

impl Single {
    pub fn parse(tag: &str, settings: Map<String, Value>, wiring: &Wiring) -> Result<Self, Refusal> {
        let kind = KINDS
            .iter()
            .find(|kind| kind.tag == tag)
            .ok_or_else(|| Refusal::new(format!("Unknown type {tag}")))?;
        let op = Op::parse(&json!({ tag: kind.settings_of_op(&settings, wiring) })).map_err(|error| {
            let field = error
                .field
                .strip_prefix(tag)
                .unwrap_or(&error.field)
                .trim_start_matches('.')
                .to_owned();
            error.at(field)
        })?;

        Ok(Self { kind, settings, op })
    }

    pub const fn tag(&self) -> &'static str {
        self.kind.tag
    }

    pub const fn settings(&self) -> &Map<String, Value> {
        &self.settings
    }

    /// The definitions of all of them. What the ports say is no setting.
    pub fn schemas(generator: &mut SchemaGenerator) -> Vec<Schema> {
        KINDS
            .iter()
            .map(|kind| {
                let mut settings = (kind.settings)(generator).to_value();
                let named = kind.spare.iter().map(|(_, setting)| *setting);
                let named: Vec<_> = named
                    .chain((kind.reads != Other::None).then_some("with"))
                    .filter(|_| kind.only.is_none())
                    .collect();

                if let Some(Value::Object(properties)) = settings.get_mut("properties") {
                    properties.retain(|name, _| !named.contains(&name.as_str()));
                }

                if let Some(Value::Array(required)) = settings.get_mut("required") {
                    required.retain(|name| !named.contains(&name.as_str().unwrap_or_default()));
                }

                let settings = Schema::try_from(settings).unwrap_or_default();
                member(kind.tag, kind.name, &settings, generator)
            })
            .collect()
    }

    fn steps(&self) -> [Placed<'_>; 1] {
        [Placed {
            place: String::new(),
            op: &self.op,
        }]
    }
}

impl Work for Single {
    fn signature(&self, wiring: &Wiring, _: &Functions) -> Signature {
        let mut inputs = vec![(DATA, Port::TABLE)];
        inputs.extend((self.kind.reads == Other::One).then_some((OTHER, Port::TABLE)));
        let spare = self.kind.spare.iter().map(|(port, _)| *port);
        let written = spare.clone().filter(|port| wiring.outputs.contains_key(*port));
        let mut signature =
            Signature::takes(&inputs).gives(std::iter::once(DATA).chain(written).map(|port| (port, Holds::Table)));
        signature.more = (self.kind.reads == Other::All).then_some(Port::SPARE);
        signature.spare = spare.collect();

        signature
    }

    fn problems(&self, wiring: &Wiring) -> Vec<Refusal> {
        let alone = self.kind.reads == Other::All && wiring.inputs.len() < 2;
        let alone =
            alone.then(|| Refusal::new("Name another input, whose rows are appended to the ones of data").at("inputs"));

        alone.into_iter().chain(self.op.problem()).collect()
    }

    fn blamed(&self) -> &'static str {
        self.kind.only.unwrap_or_default()
    }

    /// With every default written out, so that naming one changes nothing.
    fn definition(&self, settings: &mut Map<String, Value>) {
        for name in self.settings.keys() {
            settings.remove(name);
        }

        if let Value::Object(own) = self.op.settings() {
            settings.extend(own);
        }
    }

    fn compile(&self, _: &Wiring, reads: &Reads<'_>) -> Result<Frames, Refusal> {
        steps::compile(&self.steps(), reads)
    }

    fn check(&self, _: &Wiring, trial: &mut Trial<'_>) -> Result<IndexMap<String, Known>, Refusal> {
        steps::check(&self.steps(), trial)
    }

    fn body(&self, wiring: &Wiring, context: &Context) -> Result<Option<Vec<String>>, Refusal> {
        steps::body(&self.steps(), wiring, context).map(Some)
    }
}
