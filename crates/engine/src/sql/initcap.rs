//! `INITCAP`, the one function of the SQL of Polars that needs a nightly compiler.
//!
//! A query finds it in the registry that Polars has for functions of others. A formula has no such registry. There, the
//! call is handed over as a `CONCAT_WS` with a separator that says what is meant, and replaced in the expression.

use std::sync::Arc;

use polars::prelude::*;
use polars::sql::FunctionRegistry;
use polars_plan::prelude::FunctionOptions;
use sqlparser::dialect::GenericDialect;
use sqlparser::tokenizer::{Token, Tokenizer};

const NAME: &str = "initcap";
const DISGUISE: &str = "datenstrecke:initcap";

pub fn disguised(formula: &str) -> String {
    if !formula.to_lowercase().contains(NAME) {
        return formula.to_owned();
    }

    // What cannot be read stays as it is, so that Polars says what is wrong with it.
    let Ok(tokens) = Tokenizer::new(&GenericDialect {}, formula)
        .with_unescape(false)
        .tokenize()
    else {
        return formula.to_owned();
    };
    let mut written = String::with_capacity(formula.len());
    let mut rest = tokens.iter().peekable();

    while let Some(token) = rest.next() {
        match token {
            Token::Word(word)
                if word.quote_style.is_none()
                    && word.value.eq_ignore_ascii_case(NAME)
                    && rest.next_if(|next| **next == Token::LParen).is_some() =>
            {
                written.push_str(&format!("CONCAT_WS('{DISGUISE}', "));
            }
            token => written.push_str(&token.to_string()),
        }
    }

    written
}

pub fn revealed(expression: Expr) -> PolarsResult<Expr> {
    expression.try_map_expr(|part| match &part {
        Expr::Function {
            input,
            function: FunctionExpr::StringExpr(StringFunction::ConcatHorizontal { delimiter, .. }),
        } if delimiter == DISGUISE => {
            let [text] = input.as_slice() else {
                polars_bail!(SQLSyntax: "INITCAP expects 1 argument (found {})", input.len())
            };

            Ok(initcap(text.clone()))
        }
        _ => Ok(part),
    })
}

fn initcap(text: Expr) -> Expr {
    text.map(
        |text| change(&text),
        |_, field| Ok(Field::new(field.name().clone(), DataType::String)),
    )
}

fn change(text: &Column) -> PolarsResult<Column> {
    Ok(text.str()?.apply_values(|text| titled(text).into()).into_column())
}

/// Every word with one capital letter. A word ends at whatever is neither a letter nor a digit.
pub fn titled(text: &str) -> String {
    let mut written = String::with_capacity(text.len());
    let mut starts = true;

    for part in text.chars() {
        if starts {
            written.extend(part.to_uppercase());
        } else {
            written.extend(part.to_lowercase());
        }

        starts = !part.is_alphanumeric();
    }

    written
}

pub struct Registry;

impl FunctionRegistry for Registry {
    fn register(&mut self, name: &str, _: UserDefinedFunction) -> PolarsResult<()> {
        polars_bail!(ComputeError: "{name} cannot be added, the functions are fixed")
    }

    fn get_udf(&self, name: &str) -> PolarsResult<Option<UserDefinedFunction>> {
        Ok(self.contains(name).then(|| {
            let mut found = UserDefinedFunction::new(name.into(), Called);
            found.options = FunctionOptions::elementwise();
            found
        }))
    }

    fn contains(&self, name: &str) -> bool {
        name == NAME
    }
}

struct Called;

impl ColumnsUdf for Called {
    fn call_udf(&self, columns: &mut [Column]) -> PolarsResult<Column> {
        match columns {
            [text] => change(text),
            _ => polars_bail!(SQLSyntax: "INITCAP expects 1 argument (found {})", columns.len()),
        }
    }
}

impl AnonymousColumnsUdf for Called {
    fn as_column_udf(self: Arc<Self>) -> Arc<dyn ColumnsUdf> {
        self
    }

    fn deep_clone(self: Arc<Self>) -> Arc<dyn AnonymousColumnsUdf> {
        self
    }

    fn get_field(&self, _: &Schema, fields: &[Field]) -> PolarsResult<Field> {
        let name = fields.first().map_or(PlSmallStr::EMPTY, |field| field.name().clone());

        Ok(Field::new(name, DataType::String))
    }
}
