//! Polars types by the names that Polars prints in Python, such as `List(String)` or
//! `Datetime(time_unit='us', time_zone='UTC')`. Definitions and stored schemas use them.

use std::iter::Peekable;
use std::str::Chars;

use polars::prelude::*;

use crate::Refusal;

pub fn parse(text: &str) -> Result<DataType, Refusal> {
    let mut reader = Reader(text.chars().peekable());

    match reader.value() {
        Some(Written::Type(found)) if reader.done() => Ok(found),
        _ => Err(Refusal::new(format!("Unknown Polars type: {text}"))),
    }
}

pub fn name(kind: &DataType) -> String {
    let quoted = |text: &str| format!("'{text}'");

    match kind {
        DataType::Datetime(unit, zone) => {
            let zone = zone
                .as_ref()
                .map_or_else(|| "None".to_owned(), |zone| quoted(zone.as_str()));

            format!("Datetime(time_unit='{}', time_zone={zone})", unit.to_ascii())
        }
        DataType::Duration(unit) => format!("Duration(time_unit='{}')", unit.to_ascii()),
        DataType::Decimal(precision, scale) => format!("Decimal(precision={precision}, scale={scale})"),
        DataType::List(inner) => format!("List({})", name(inner)),
        DataType::Array(inner, width) => format!("Array({}, shape=({width},))", name(inner)),
        DataType::Struct(fields) => {
            let fields: Vec<_> = fields
                .iter()
                .map(|field| format!("{}: {}", quoted(field.name().as_str()), name(field.dtype())))
                .collect();

            format!("Struct({{{}}})", fields.join(", "))
        }
        DataType::Enum(categories, _) => {
            let names: Vec<_> = categories.categories().values_iter().map(quoted).collect();

            format!("Enum(categories=[{}])", names.join(", "))
        }
        DataType::Categorical(..) => "Categorical".to_owned(),
        plain => format!("{plain:?}"),
    }
}

/// A type that stands without anything in brackets, with what Polars takes for the rest.
fn plain(name: &str) -> Option<DataType> {
    Some(match name {
        "Boolean" => DataType::Boolean,
        "Int8" => DataType::Int8,
        "Int16" => DataType::Int16,
        "Int32" => DataType::Int32,
        "Int64" => DataType::Int64,
        "Int128" => DataType::Int128,
        "UInt8" => DataType::UInt8,
        "UInt16" => DataType::UInt16,
        "UInt32" => DataType::UInt32,
        "UInt64" => DataType::UInt64,
        "UInt128" => DataType::UInt128,
        "Float16" => DataType::Float16,
        "Float32" => DataType::Float32,
        "Float64" => DataType::Float64,
        "Decimal" => DataType::Decimal(38, 0),
        "String" | "Utf8" => DataType::String,
        "Binary" => DataType::Binary,
        "Date" => DataType::Date,
        "Time" => DataType::Time,
        "Datetime" => DataType::Datetime(TimeUnit::Microseconds, None),
        "Duration" => DataType::Duration(TimeUnit::Microseconds),
        "Null" => DataType::Null,
        "Categorical" => DataType::from_categories(Categories::global()),
        _ => return None,
    })
}

enum Written {
    Type(DataType),
    Text(String),
    Number(usize),
    Nothing,
    Items(Vec<Written>),
    Fields(Vec<Field>),
}

struct Reader<'a>(Peekable<Chars<'a>>);

impl Reader<'_> {
    fn next(&mut self) -> Option<char> {
        while self.0.next_if(|next| next.is_whitespace()).is_some() {}
        self.0.peek().copied()
    }

    fn take(&mut self, wanted: char) -> bool {
        self.next() == Some(wanted) && self.0.next().is_some()
    }

    fn done(&mut self) -> bool {
        self.next().is_none()
    }

    fn while_next(&mut self, wanted: fn(char) -> bool) -> String {
        std::iter::from_fn(|| self.0.next_if(|next| wanted(*next))).collect()
    }

    fn value(&mut self) -> Option<Written> {
        match self.next()? {
            quote @ ('\'' | '"') => {
                self.0.next();
                let text: String = self.0.by_ref().take_while(|next| *next != quote).collect();
                Some(Written::Text(text))
            }
            '0'..='9' => self
                .while_next(|next| next.is_ascii_digit())
                .parse()
                .ok()
                .map(Written::Number),
            '[' => self.items('[', ']').map(Written::Items),
            '(' => self.items('(', ')').map(Written::Items),
            '{' => self.fields().map(Written::Fields),
            _ => {
                let name = self.while_next(|next| next.is_alphanumeric() || next == '_');

                if name == "None" {
                    Some(Written::Nothing)
                } else {
                    self.named(&name).map(Written::Type)
                }
            }
        }
    }

    fn items(&mut self, open: char, close: char) -> Option<Vec<Written>> {
        let mut items = Vec::new();
        self.take(open);

        while !self.take(close) {
            // The name of an argument says nothing that its place does not say as well.
            let ahead: String = self
                .0
                .clone()
                .take_while(|next| *next == '_' || next.is_alphanumeric())
                .collect();

            if self.0.clone().nth(ahead.chars().count()) == Some('=') {
                self.0.nth(ahead.chars().count());
            }

            items.push(self.value()?);
            self.take(',');
        }

        Some(items)
    }

    fn fields(&mut self) -> Option<Vec<Field>> {
        let mut fields = Vec::new();
        self.take('{');

        while !self.take('}') {
            let Written::Text(name) = self.value()? else {
                return None;
            };

            if !self.take(':') {
                return None;
            }

            let Written::Type(kind) = self.value()? else {
                return None;
            };
            fields.push(Field::new(name.into(), kind));
            self.take(',');
        }

        Some(fields)
    }

    fn named(&mut self, name: &str) -> Option<DataType> {
        if self.next() != Some('(') {
            return plain(name);
        }

        let mut items = self.items('(', ')')?.into_iter();
        let (first, second) = (items.next(), items.next());

        Some(match (name, first, second) {
            ("Datetime", first, zone) => {
                let zone = match zone {
                    Some(Written::Text(zone)) => TimeZone::opt_try_new(Some(zone)).ok()?,
                    _ => None,
                };

                DataType::Datetime(unit(first.as_ref())?, zone)
            }
            ("Duration", first, _) => DataType::Duration(unit(first.as_ref())?),
            ("Decimal", Some(Written::Number(precision)), Some(Written::Number(scale))) => {
                DataType::Decimal(precision, scale)
            }
            ("List", Some(Written::Type(inner)), _) => DataType::List(Box::new(inner)),
            ("Array", Some(Written::Type(inner)), Some(Written::Number(width))) => {
                DataType::Array(Box::new(inner), width)
            }
            ("Array", Some(Written::Type(inner)), Some(Written::Items(shape))) => {
                shape.iter().rev().try_fold(inner, |inner, width| match width {
                    Written::Number(width) => Some(DataType::Array(Box::new(inner), *width)),
                    _ => None,
                })?
            }
            ("Struct", Some(Written::Fields(fields)), _) => DataType::Struct(fields),
            ("Enum", Some(Written::Items(names)), _) => {
                let names = names.into_iter().map(|name| {
                    if let Written::Text(name) = name {
                        Some(name)
                    } else {
                        None
                    }
                });
                let names = names.collect::<Option<Vec<_>>>()?;

                DataType::from_frozen_categories(FrozenCategories::new(names.iter().map(String::as_str)).ok()?)
            }
            (_, None, _) => plain(name)?,
            _ => return None,
        })
    }
}

fn unit(written: Option<&Written>) -> Option<TimeUnit> {
    match written {
        None => Some(TimeUnit::Microseconds),
        Some(Written::Text(unit)) => match unit.as_str() {
            "ns" => Some(TimeUnit::Nanoseconds),
            "us" => Some(TimeUnit::Microseconds),
            "ms" => Some(TimeUnit::Milliseconds),
            _ => None,
        },
        Some(_) => None,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_type_is_written_as_it_was_read() {
        for text in [
            "Int64",
            "Datetime(time_unit='us', time_zone='Europe/Berlin')",
            "Datetime(time_unit='ms', time_zone=None)",
            "Duration(time_unit='ns')",
            "Decimal(precision=10, scale=2)",
            "List(Struct({'a': Int64, 'b c': List(String)}))",
            "Array(Float32, shape=(3,))",
            "Enum(categories=['low', 'high'])",
            "Null",
        ] {
            assert_eq!(name(&parse(text).unwrap()), text);
        }
    }

    #[test]
    fn short_forms_are_read_too() {
        assert_eq!(
            parse("Datetime").unwrap(),
            DataType::Datetime(TimeUnit::Microseconds, None)
        );
        assert_eq!(
            parse(" List( Int64 ) ").unwrap(),
            DataType::List(Box::new(DataType::Int64))
        );
        assert_eq!(
            parse("Datetime('ms')").unwrap(),
            DataType::Datetime(TimeUnit::Milliseconds, None)
        );
    }

    #[test]
    fn what_is_no_type_is_refused() {
        for text in ["Integer", "List", "List(", "Int64)", "Datetime('days')", ""] {
            assert_eq!(parse(text).unwrap_err().message, format!("Unknown Polars type: {text}"));
        }
    }
}
