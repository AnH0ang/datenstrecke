//! Python steps: plain functions whose type hints define inputs, outputs and settings.

use indexmap::IndexMap;
use ruff_python_ast::token::TokenKind;
use ruff_python_ast::{Expr, Mod, ModModule, Parameter, Stmt, StmtFunctionDef, UnaryOp};
use ruff_python_parser::{Mode, ParseOptions, Parsed, parse_module, parse_unchecked};
use ruff_text_size::{Ranged, TextRange};
use serde::{Deserialize, Serialize};
use serde_json::{Map, Value, json};

use super::Functions;
use crate::Refusal;
use crate::flow::{Files, Holds};

/// What a traceback calls code that stands in the flow itself.
pub const INLINE: &str = "<code>";

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Hint {
    Lazy,
    Eager,
    Model,
    Estimator,
    Score,
    Loss,
}

impl Hint {
    pub const fn holds(self) -> Option<Holds> {
        match self {
            Self::Lazy | Self::Eager => Some(Holds::Table),
            Self::Model | Self::Estimator => Some(Holds::Model),
            Self::Score | Self::Loss => None,
        }
    }
}

#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct StepParam {
    pub name: String,
    #[serde(rename = "type")]
    pub kind: String,
    pub required: bool,
    pub default: Value,
}

/// A step function as its source text describes it.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct StepFunction {
    pub function: String,
    pub file: String,
    pub line: usize,
    pub description: String,
    pub inputs: IndexMap<String, Hint>,
    /// By port. One result without a name takes the port `data` or `model`.
    pub outputs: IndexMap<String, Hint>,
    pub params: Vec<StepParam>,
    /// The argument that takes the context of the run.
    pub context: Option<String>,
    /// The argument that takes the label column, for a function that trains a model.
    pub labels: Option<String>,
}

impl StepFunction {
    fn gives(&self, hint: Hint) -> bool {
        self.outputs.values().any(|found| *found == hint)
    }

    /// Whether it fits an estimator for a `train_python` transform, and is no step of its own.
    pub fn trains(&self) -> bool {
        self.gives(Hint::Estimator)
    }

    /// Whether it measures a model on rows, and is no step of its own.
    pub fn measures(&self) -> bool {
        self.gives(Hint::Score) || self.gives(Hint::Loss)
    }

    /// Whether it only transforms a plan. Its schema is known without data.
    pub fn is_lazy(&self) -> bool {
        self.inputs
            .values()
            .chain(self.outputs.values())
            .all(|hint| *hint == Hint::Lazy)
    }

    pub fn ports(&self) -> IndexMap<String, Holds> {
        self.outputs
            .iter()
            .filter_map(|(name, hint)| Some((name.clone(), hint.holds()?)))
            .collect()
    }

    /// What does not fit between the settings of a transform and the keyword arguments.
    pub fn params_check<'a>(&self, given: impl Iterator<Item = &'a String> + Clone) -> Result<(), Refusal> {
        for name in given.clone() {
            if !self.params.iter().any(|param| param.name == *name) {
                return Err(
                    Refusal::new(format!("{} has no argument {name}", self.function)).at(format!("params.{name}"))
                );
            }
        }

        for param in self.params.iter().filter(|param| param.required) {
            if !given.clone().any(|name| *name == param.name) {
                let message = format!("{} needs the parameter {}", self.function, param.name);

                return Err(Refusal::new(message).at(format!("params.{}", param.name)));
            }
        }

        Ok(())
    }
}

pub fn module_name(path: &str) -> String {
    let name = path.trim_end_matches(".py").replace('/', ".");

    name.strip_suffix(".__init__").map_or(name.clone(), str::to_owned)
}

pub fn is_python(path: &str) -> bool {
    std::path::Path::new(path)
        .extension()
        .is_some_and(|extension| extension == "py")
}

/// Every step function in the Python files of a project.
pub fn describe(files: &Files) -> Functions {
    files
        .iter()
        .filter(|(path, _)| is_python(path) && !path.starts_with("tests/"))
        .flat_map(|(path, text)| read(text, &module_name(path), path))
        .map(|step| (step.function.clone(), step))
        .collect()
}

/// The function that code in a flow runs: the last one with type hints. The ones above it are its helpers.
pub fn inline(code: &str) -> Option<StepFunction> {
    let mut found: Vec<_> = read(code, "", INLINE)
        .into_iter()
        .filter(|step| !step.ports().is_empty() && !step.trains())
        .collect();

    found.pop().map(|step| StepFunction {
        function: step.function.trim_start_matches(':').to_owned(),
        ..step
    })
}

/// The first place at which code is no Python, with its line.
pub fn syntax_error(code: &str) -> Option<(usize, String)> {
    let parsed = parse_unchecked(code, ParseOptions::from(Mode::Module));
    let error = parsed.errors().first()?;
    let place = error.location.start().to_usize();

    // The parser only misses something at the end of the text. Python names the bracket that is still open there.
    if place >= code.trim_end().len()
        && let Some(open) = left_open(&parsed)
    {
        let place = open.start().to_usize();

        return Some((line_of(code, place), format!("'{}' was never closed", &code[open])));
    }

    Some((line_of(code, place), error.error.to_string()))
}

fn left_open(parsed: &Parsed<Mod>) -> Option<TextRange> {
    let mut open = Vec::new();

    for token in parsed.tokens() {
        match token.kind() {
            TokenKind::Lpar | TokenKind::Lsqb | TokenKind::Lbrace => open.push(token.range()),
            TokenKind::Rpar | TokenKind::Rsqb | TokenKind::Rbrace => _ = open.pop(),
            _ => {}
        }
    }

    open.pop()
}

fn line_of(text: &str, offset: usize) -> usize {
    text.get(..offset).unwrap_or(text).matches('\n').count() + 1
}

/// The functions of a module whose result is a frame, a model or a `TypedDict` of them, or that fit an estimator.
///
/// A function that takes one frame and nothing else and returns a number measures a model.
fn read(text: &str, module: &str, path: &str) -> Vec<StepFunction> {
    let Ok(parsed) = parse_module(text) else {
        return Vec::new();
    };
    let source = Source {
        text,
        tree: parsed.into_syntax(),
    };
    let results = source.results();

    source
        .tree
        .body
        .iter()
        .filter_map(|statement| match statement {
            Stmt::FunctionDef(function) if !function.is_async => source.step(function, &results, module, path),
            _ => None,
        })
        .collect()
}

struct Source<'a> {
    text: &'a str,
    tree: ModModule,
}

impl Source<'_> {
    fn written(&self, item: &impl Ranged) -> &str {
        &self.text[item.range()]
    }

    /// The name of a type without its module: `LazyFrame` for `pl.LazyFrame`.
    fn type_name(&self, annotation: Option<&Expr>) -> &str {
        annotation.map_or("", |annotation| {
            let written = self.written(annotation).trim_matches(['\'', '"']);
            written.rsplit('.').next().unwrap_or(written)
        })
    }

    fn hint(&self, annotation: Option<&Expr>) -> Option<Hint> {
        match self.type_name(annotation) {
            "LazyFrame" => Some(Hint::Lazy),
            "DataFrame" => Some(Hint::Eager),
            "Model" => Some(Hint::Model),
            _ => None,
        }
    }

    /// Every `TypedDict` whose fields are frames or models. It names several results.
    fn results(&self) -> IndexMap<String, IndexMap<String, Hint>> {
        let classes = self.tree.body.iter().filter_map(|statement| match statement {
            Stmt::ClassDef(class)
                if class
                    .bases()
                    .iter()
                    .any(|base| self.written(base).ends_with("TypedDict")) =>
            {
                Some(class)
            }
            _ => None,
        });

        classes
            .map(|class| {
                let fields = class.body.iter().filter_map(|line| match line {
                    Stmt::AnnAssign(field) => Some((
                        self.written(&*field.target).to_owned(),
                        self.hint(Some(&field.annotation))?,
                    )),
                    _ => None,
                });

                (class.name.to_string(), fields.collect())
            })
            .collect()
    }

    fn step(
        &self,
        function: &StmtFunctionDef,
        results: &IndexMap<String, IndexMap<String, Hint>>,
        module: &str,
        path: &str,
    ) -> Option<StepFunction> {
        let returned = function.returns.as_deref()?;
        let arguments: Vec<&Parameter> = function
            .parameters
            .posonlyargs
            .iter()
            .chain(&function.parameters.args)
            .map(|found| &found.parameter)
            .collect();
        let inputs: IndexMap<_, _> = arguments
            .iter()
            .filter_map(|argument| Some((argument.name.to_string(), self.hint(argument.annotation())?)))
            .collect();
        let named = |names: &[&str]| {
            let mut found = arguments
                .iter()
                .filter(|argument| names.contains(&self.type_name(argument.annotation())));
            found.next().map(|argument| argument.name.to_string())
        };
        let measured = match self.type_name(Some(returned)) {
            "float" => Some(Hint::Score),
            "Loss" => Some(Hint::Loss),
            _ => None,
        };
        let outputs = if self.type_name(Some(returned)) == "BaseEstimator" {
            IndexMap::from([("model".to_owned(), Hint::Estimator)])
        } else if let Some(hint) = self.hint(Some(returned)) {
            let port = if hint == Hint::Model { "model" } else { "data" };
            IndexMap::from([(port.to_owned(), hint)])
        } else if let Some(hint) = measured {
            let alone = arguments.len() == 1 && inputs.values().eq([&Hint::Eager]);
            alone.then(|| IndexMap::from([("metric".to_owned(), hint)]))?
        } else {
            results
                .get(self.written(returned))
                .filter(|fields| !fields.is_empty())?
                .clone()
        };
        let params = function.parameters.kwonlyargs.iter().map(|argument| StepParam {
            name: argument.parameter.name.to_string(),
            kind: argument
                .parameter
                .annotation()
                .map_or_else(|| "Any".to_owned(), |hint| self.written(hint).to_owned()),
            required: argument.default.is_none(),
            default: argument.default.as_deref().and_then(literal).unwrap_or_default(),
        });

        Some(StepFunction {
            function: format!("{module}:{}", function.name),
            file: path.to_owned(),
            line: line_of(self.text, function.name.range().start().to_usize()),
            description: docstring(function),
            inputs,
            outputs,
            params: params.collect(),
            context: named(&["Context", "RunContext"]),
            labels: named(&["Series"]),
        })
    }
}

/// The first line of what a function says about itself.
fn docstring(function: &StmtFunctionDef) -> String {
    match function.body.first() {
        Some(Stmt::Expr(statement)) => match &*statement.value {
            Expr::StringLiteral(text) => text
                .value
                .to_str()
                .trim()
                .lines()
                .next()
                .unwrap_or_default()
                .trim_end()
                .to_owned(),
            _ => String::new(),
        },
        _ => String::new(),
    }
}

/// A value that stands in the source as it is. Anything that has to be computed is none.
fn literal(expression: &Expr) -> Option<Value> {
    Some(match expression {
        Expr::StringLiteral(text) => text.value.to_str().into(),
        Expr::BooleanLiteral(found) => found.value.into(),
        Expr::NoneLiteral(_) => Value::Null,
        Expr::NumberLiteral(number) => match &number.value {
            ruff_python_ast::Number::Int(whole) => whole.as_i64()?.into(),
            ruff_python_ast::Number::Float(number) => (*number).into(),
            ruff_python_ast::Number::Complex { .. } => return None,
        },
        Expr::UnaryOp(negative) if negative.op == UnaryOp::USub => match literal(&negative.operand)? {
            Value::Number(number) => match number.as_i64() {
                Some(whole) => (-whole).into(),
                None => json!(-number.as_f64()?),
            },
            _ => return None,
        },
        Expr::List(list) => list.elts.iter().map(literal).collect::<Option<Vec<_>>>()?.into(),
        Expr::Tuple(tuple) => tuple.elts.iter().map(literal).collect::<Option<Vec<_>>>()?.into(),
        Expr::Dict(entries) => {
            let entries = entries.items.iter().map(|item| match literal(item.key.as_ref()?)? {
                Value::String(key) => Some((key, literal(&item.value)?)),
                _ => None,
            });

            Value::Object(entries.collect::<Option<Map<_, _>>>()?)
        }
        _ => return None,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    const SOURCE: &str = r#"
from typing import TypedDict
import polars as pl
from datenstrecke import Context, Loss, Model

class Parts(TypedDict):
    good: pl.LazyFrame
    bad: pl.LazyFrame

def helper(x):
    return x

def divide(orders: pl.LazyFrame, *, least: int = 5, names: list[str] = ["a", "b"], other: float) -> Parts:
    """Divides the orders.

    More about it.
    """

def score(model: Model, rows: "pl.DataFrame", ctx: Context) -> pl.DataFrame:
    return rows

def fit(features: pl.DataFrame, labels: pl.Series) -> BaseEstimator: ...

def cost(rows: pl.DataFrame) -> Loss: ...

def ratio(one: float) -> float: ...
"#;

    #[test]
    fn a_function_is_described_by_its_type_hints() {
        let files = Files::from([
            ("steps/parts.py".to_owned(), SOURCE.to_owned()),
            ("tests/x.py".into(), SOURCE.into()),
        ]);
        let found = describe(&files);

        assert_eq!(
            found.keys().collect::<Vec<_>>(),
            [
                "steps.parts:divide",
                "steps.parts:score",
                "steps.parts:fit",
                "steps.parts:cost",
            ]
        );

        let divide = &found["steps.parts:divide"];
        assert_eq!(divide.description, "Divides the orders.");
        assert_eq!(divide.line, 13);
        assert_eq!(
            divide.outputs,
            IndexMap::from([("good".into(), Hint::Lazy), ("bad".into(), Hint::Lazy)])
        );
        assert!(divide.is_lazy());
        assert_eq!(
            divide.params[1],
            StepParam {
                name: "names".into(),
                kind: "list[str]".into(),
                required: false,
                default: json!(["a", "b"]),
            }
        );
        assert!(divide.params[2].required);

        let score = &found["steps.parts:score"];
        assert_eq!((score.context.as_deref(), score.is_lazy()), (Some("ctx"), false));
        assert_eq!(score.inputs["model"], Hint::Model);
        assert!(found["steps.parts:fit"].trains() && found["steps.parts:cost"].measures());
    }

    #[test]
    fn code_in_a_flow_runs_its_last_function() {
        let code = "import polars as pl\n\ndef one(a: pl.LazyFrame) -> pl.LazyFrame:\n    return a\n\n\
                    def two(b: pl.LazyFrame) -> pl.LazyFrame:\n    return one(b)\n";

        assert_eq!(inline(code).unwrap().function, "two");
        assert_eq!(inline("x = 1"), None);
        assert_eq!(syntax_error("a = 1\nb = = 2\n").unwrap().0, 2);
        assert_eq!(
            syntax_error("a = 1\ndef f(orders:\n"),
            Some((2, "'(' was never closed".to_owned()))
        );
        assert_eq!(syntax_error(code), None);
    }

    #[test]
    fn settings_have_to_fit_the_arguments() {
        let files = Files::from([("steps/parts.py".to_owned(), SOURCE.to_owned())]);
        let step = &describe(&files)["steps.parts:divide"];

        let error = step.params_check(["leats".to_owned()].iter()).unwrap_err();
        assert_eq!(
            (error.field.as_str(), error.message.as_str()),
            ("params.leats", "steps.parts:divide has no argument leats")
        );
        assert_eq!(step.params_check([].iter()).unwrap_err().field, "params.other");
        assert!(step.params_check(["other".to_owned()].iter()).is_ok());
    }
}
