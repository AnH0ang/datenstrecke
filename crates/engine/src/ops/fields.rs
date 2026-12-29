//! What the texts in a definition name. The form in the Studio offers what fits the `format` of a field.

use std::borrow::Cow;
use std::marker::PhantomData;

use schemars::{JsonSchema, Schema, SchemaGenerator, json_schema};
use serde::ser::SerializeMap;
use serde::{Serialize, Serializer};

/// Names to something, as a dataset, a transform or a port is named.
pub struct ByName<T>(PhantomData<T>);

impl<T> Default for ByName<T> {
    fn default() -> Self {
        Self(PhantomData)
    }
}

impl<T> Serialize for ByName<T> {
    fn serialize<S: Serializer>(&self, serializer: S) -> Result<S::Ok, S::Error> {
        serializer.serialize_map(Some(0))?.end()
    }
}

impl<T: JsonSchema> JsonSchema for ByName<T> {
    fn inline_schema() -> bool {
        true
    }

    fn schema_name() -> Cow<'static, str> {
        format!("{}ByName", T::schema_name()).into()
    }

    fn json_schema(generator: &mut SchemaGenerator) -> Schema {
        json_schema!({
            "type": "object",
            "propertyNames": { "pattern": NAME },
            "additionalProperties": generator.subschema_for::<T>(),
        })
    }
}

/// What a dataset, a transform, a port or a parameter may be called.
pub const NAME: &str = "^[a-z][a-z0-9_]*$";

macro_rules! formats {
    ($($(#[$about:meta])* $name:ident => $schema:tt),+ $(,)?) => {
        $(
            $(#[$about])*
            pub struct $name;

            impl JsonSchema for $name {
                fn inline_schema() -> bool {
                    true
                }

                fn schema_name() -> Cow<'static, str> {
                    stringify!($name).into()
                }

                fn json_schema(_: &mut SchemaGenerator) -> Schema {
                    json_schema!($schema)
                }
            }
        )+
    };
}

formats! {
    ColumnName => { "type": "string", "format": "column" },
    /// A column of the input that is joined.
    OtherColumn => { "type": "string", "format": "other_column" },
    NewColumn => { "type": "string", "format": "new_column", "minLength": 1 },
    Expression => { "type": "string", "format": "expression" },
    Condition => { "type": "string", "format": "condition" },
    Pattern => { "type": "string", "format": "pattern", "minLength": 1 },
    DateFormat => { "type": "string", "format": "date_format" },
    /// A text of several lines, such as a key.
    Multiline => { "type": "string", "format": "multiline" },
    InputPort => { "type": "string", "format": "input" },
    OutputPort => { "type": "string", "format": "output", "pattern": "^[a-z][a-z0-9_]*$" },
    Named => { "type": "string", "pattern": "^[a-z][a-z0-9_]*$" },
    /// Terms such as `spend DESC NULLS LAST`. One of them may stand without a list.
    Order => { "type": "array", "items": { "type": "string", "format": "order" }, "minItems": 1, "x-single": true },
    AnyOrder => { "type": "array", "items": { "type": "string", "format": "order" }, "x-single": true },
    /// A value that is the same for every row.
    Fixed => { "type": ["boolean", "number", "string", "null"] },
    /// A number, or a time such as `2h`.
    Tolerance => { "type": ["string", "number"] },
    Heading => { "type": ["string", "integer", "boolean"] },
}
