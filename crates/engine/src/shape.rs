//! The shape of what stands in a file. The types say it once: forms, editors and the validation all follow from them.

use std::any::TypeId;
use std::collections::HashMap;
use std::sync::{Arc, LazyLock, RwLock};

use jsonschema::error::{TypeKind, ValidationErrorKind};
use jsonschema::{JsonType, ValidationError, Validator};
use schemars::generate::SchemaSettings;
use schemars::{JsonSchema, Schema, SchemaGenerator};
use serde::de::DeserializeOwned;
use serde_json::{Map, Value, json};

use crate::Refusal;
use crate::names::{listed, suggest};

/// A value as its type, or everything that is wrong with it.
pub fn read<T: DeserializeOwned + JsonSchema + 'static>(value: &Value) -> Result<T, Vec<Refusal>> {
    let validator = validator_of::<T>();

    if !validator.is_valid(value) {
        let found: Vec<_> = validator
            .iter_errors(value)
            .flat_map(|error| explained(&error))
            .collect();

        if !found.is_empty() {
            return Err(found);
        }
    }

    // What the schema cannot say, such as a type that does not exist, is said by the type itself.
    serde_path_to_error::deserialize(value.clone())
        .map_err(|error| vec![Refusal::new(error.inner().to_string()).at(error.path().to_string())])
}

/// The JSON Schema of a type, with everything that it uses under `$defs`.
pub fn schema_of<T: JsonSchema>(title: &str) -> Value {
    let mut schema = generator().into_root_schema_for::<T>();
    schema.insert("title".into(), title.into());
    let mut schema = schema.to_value();
    marks_remove(&mut schema);

    schema
}

/// What only the validation needs to know, and how wide a number is in Rust.
fn marks_remove(schema: &mut Value) {
    const NUMBERS: [&str; 8] = ["double", "float", "int32", "int64", "uint", "uint8", "uint32", "uint64"];

    match schema {
        Value::Object(entries) => {
            entries.retain(|key, value| {
                let width = key == "format" && value.as_str().is_some_and(|format| NUMBERS.contains(&format));

                !key.starts_with("x-") && !width
            });
            entries.values_mut().for_each(marks_remove);
        }
        Value::Array(items) => items.iter_mut().for_each(marks_remove),
        _ => {}
    }
}

fn generator() -> SchemaGenerator {
    SchemaSettings::draft2020_12().into_generator()
}

fn validator_of<T: JsonSchema + 'static>() -> Arc<Validator> {
    static KNOWN: LazyLock<RwLock<HashMap<TypeId, Arc<Validator>>>> = LazyLock::new(RwLock::default);

    if let Some(known) = KNOWN
        .read()
        .expect("nobody panics while writing")
        .get(&TypeId::of::<T>())
    {
        return Arc::clone(known);
    }

    let mut schema = generator().into_root_schema_for::<T>().to_value();
    let definitions = schema["$defs"].clone();
    families_decide(&mut schema, &definitions);
    singles_allow(&mut schema);
    let validator = Arc::new(jsonschema::validator_for(&schema).expect("the schema of a type is valid"));
    KNOWN
        .write()
        .expect("nobody panics while writing")
        .insert(TypeId::of::<T>(), Arc::clone(&validator));

    validator
}

/// Where a list of one may stand without brackets, a file is right either way. Forms only write the list.
fn singles_allow(schema: &mut Value) {
    match schema {
        Value::Object(entries) => {
            entries.values_mut().for_each(singles_allow);

            if entries.remove("x-single").is_some() {
                let single = entries.get("items").cloned().unwrap_or_default();
                let list = Value::Object(std::mem::take(entries));
                entries.insert("anyOf".into(), json!([single, list]));
            }
        }
        Value::Array(items) => items.iter_mut().for_each(singles_allow),
        _ => {}
    }
}

/// How a family says which member a value is, such as which op.
#[derive(Clone, Copy)]
pub enum Chosen {
    /// By the one key that only this member has.
    Key,
    /// By the field `type`.
    Type,
}

/// The schema of a family. Every member has its own definition.
pub fn family(chosen: Chosen, members: Vec<Schema>) -> Schema {
    let by = match chosen {
        Chosen::Key => "key",
        Chosen::Type => "type",
    };

    schemars::json_schema!({ "oneOf": members, "x-family": by })
}

/// The definition of a member that is chosen by its key: that key, and the fields that all members share.
pub fn member<Shared: JsonSchema, T: JsonSchema>(tag: &str, name: &str, generator: &mut SchemaGenerator) -> Schema {
    let mut properties = Shared::json_schema(generator).remove("properties").unwrap_or_default();
    properties[tag] = generator.subschema_for::<T>().to_value();
    let schema = json!({
        "title": name, "type": "object", "properties": properties, "required": [tag], "additionalProperties": false,
    });
    generator.definitions_mut().insert(name.to_owned(), schema);

    schemars::json_schema!({ "$ref": format!("#/$defs/{name}") })
}

/// Lets the tag decide which member a value is held to. `oneOf` would try them all, and tell the errors of each.
fn families_decide(schema: &mut Value, definitions: &Value) {
    match schema {
        Value::Object(entries) => {
            entries
                .values_mut()
                .for_each(|inner| families_decide(inner, definitions));

            let Some(by) = entries.remove("x-family") else { return };
            let Some(Value::Array(members)) = entries.remove("oneOf") else {
                return;
            };
            let mut tags = Vec::new();
            let mut rules = Vec::new();

            for member in members {
                let name = member["$ref"]
                    .as_str()
                    .unwrap_or_default()
                    .rsplit('/')
                    .next()
                    .unwrap_or_default();
                let known = &definitions[name];

                if by == "key" {
                    let tag = known["required"][0].clone();
                    rules.push(json!({ "if": { "required": [tag] }, "then": member }));
                    tags.push(json!({ "required": [tag] }));
                } else {
                    let tag = known["properties"]["type"]["const"].clone();
                    rules.push(json!({ "if": { "properties": { "type": { "const": tag } } }, "then": member }));
                    tags.push(tag);
                }
            }

            entries.insert("type".into(), "object".into());

            if by == "key" {
                entries.insert("anyOf".into(), tags.into());
            } else {
                entries.insert("properties".into(), json!({ "type": { "enum": tags } }));
                entries.insert("required".into(), json!(["type"]));
                rules = vec![json!({ "if": { "required": ["type"] }, "then": { "allOf": rules } })];
            }

            entries.insert("allOf".into(), rules.into());
        }
        Value::Array(items) => items.iter_mut().for_each(|inner| families_decide(inner, definitions)),
        _ => {}
    }
}

/// An error as people should read it. One of a list of alternatives becomes the errors of the one that was meant.
#[expect(clippy::too_many_lines, reason = "one arm for each keyword of JSON Schema")]
fn explained(error: &ValidationError<'_>) -> Vec<Refusal> {
    let place = error
        .instance_path()
        .as_str()
        .trim_start_matches('/')
        .replace('/', ".")
        .replace("~1", "/");
    let last = place.rsplit('.').next().unwrap_or_default();
    let refused = |message: String, code: &'static str| vec![Refusal::new(message).at(place.clone()).with_code(code)];
    let within = |name: &str| {
        if place.is_empty() {
            name.to_owned()
        } else {
            format!("{place}.{name}")
        }
    };

    match error.kind() {
        ValidationErrorKind::AdditionalProperties { unexpected } => unexpected
            .iter()
            .map(|name| {
                Refusal::new(format!("Unknown field {name}"))
                    .at(within(name))
                    .with_code("extra_forbidden")
            })
            .collect(),
        ValidationErrorKind::Required { property } => {
            let name = property.as_str().unwrap_or_default();

            vec![
                Refusal::new(format!("Missing field {name}"))
                    .at(within(name))
                    .with_code("missing"),
            ]
        }
        ValidationErrorKind::MinItems { limit: 1 } | ValidationErrorKind::MinProperties { limit: 1 } => {
            refused(format!("{last} is empty. Give at least one"), "too_short")
        }
        ValidationErrorKind::MinItems { limit } | ValidationErrorKind::MinProperties { limit } => {
            let found = error
                .instance()
                .as_array()
                .map(Vec::len)
                .or_else(|| error.instance().as_object().map(Map::len));

            refused(
                format!("{last} needs {limit}, and has {}", found.unwrap_or_default()),
                "too_short",
            )
        }
        ValidationErrorKind::MaxItems { limit } => refused(format!("{last} takes {limit} at most"), "too_long"),
        ValidationErrorKind::MinLength { .. } => refused(format!("{last} is empty"), "string_too_short"),
        ValidationErrorKind::Pattern { pattern } if pattern.contains("[a-z][a-z0-9_]*") => {
            let name = shown(error.instance());

            refused(
                format!("{name} is not a valid name. Use lower-case letters, digits and _"),
                "string_pattern_mismatch",
            )
        }
        // The path of the error is the one of the mapping, and its value the key that is wrong.
        ValidationErrorKind::PropertyNames { error: inner } => explained(inner)
            .into_iter()
            .map(|refusal| refusal.at(within(&shown(inner.instance()))))
            .collect(),
        ValidationErrorKind::Pattern { .. } => refused(
            format!("{last} does not take {}", shown(error.instance())),
            "string_pattern_mismatch",
        ),
        ValidationErrorKind::Minimum { limit } => refused(format!("{last} must be at least {limit}"), "too_small"),
        ValidationErrorKind::Maximum { limit } => refused(format!("{last} must be at most {limit}"), "too_large"),
        ValidationErrorKind::ExclusiveMinimum { limit } => {
            refused(format!("{last} must be more than {limit}"), "too_small")
        }
        ValidationErrorKind::ExclusiveMaximum { limit } => {
            refused(format!("{last} must be less than {limit}"), "too_large")
        }
        ValidationErrorKind::AnyOf { context } if untagged(context) => {
            let known: Vec<_> = context.iter().flatten().filter_map(required).collect();
            let keys = error.instance().as_object().into_iter().flat_map(Map::keys);

            match keys.into_iter().find(|key| !SHARED.contains(&key.as_str())) {
                Some(key) => refused(unknown_type(key, &known), "union_tag_invalid"),
                None => refused(
                    "Say what this is: an op or a check needs one key".into(),
                    "union_tag_not_found",
                ),
            }
        }
        ValidationErrorKind::Enum { options } => {
            let known: Vec<_> = options.as_array().into_iter().flatten().map(shown).collect();
            let name = shown(error.instance());

            if last == "type" {
                let place = place
                    .strip_suffix("type")
                    .unwrap_or_default()
                    .trim_end_matches('.')
                    .to_owned();

                return vec![
                    Refusal::new(unknown_type(&name, &known))
                        .at(place)
                        .with_code("union_tag_invalid"),
                ];
            }

            refused(
                format!(
                    "{name} is unknown{}",
                    suggest(&name, &known, &format!(". Use one of: {}", listed(&known)))
                ),
                "enum",
            )
        }
        ValidationErrorKind::Constant { expected_value } => {
            refused(format!("{last} must be {}", shown(expected_value)), "literal_error")
        }
        ValidationErrorKind::Type { kind } => refused(format!("{last} must be {}", article(kind)), "type"),
        ValidationErrorKind::OneOfNotValid { context } | ValidationErrorKind::AnyOf { context } => {
            alternatives(context, error)
        }
        _ => refused(error.to_string(), "invalid"),
    }
}

/// The fields that every op or check has beside the key that says what it is.
const SHARED: [&str; 5] = ["enabled", "comment", "color", "group", "severity"];

fn untagged(context: &[Vec<ValidationError<'_>>]) -> bool {
    context.iter().flatten().all(|error| required(error).is_some())
}

fn required(error: &ValidationError<'_>) -> Option<String> {
    match error.kind() {
        ValidationErrorKind::Required { property } => Some(shown(property)),
        _ => None,
    }
}

fn unknown_type(name: &str, known: &[String]) -> String {
    let mut known = known.to_vec();
    known.sort_unstable();

    format!(
        "Unknown type {name}{}",
        suggest(name, &known, &format!(". Use one of: {}", listed(&known)))
    )
}

/// The errors of the alternative that comes closest, which is the one that gets furthest into the value.
fn alternatives(context: &[Vec<ValidationError<'_>>], error: &ValidationError<'_>) -> Vec<Refusal> {
    let depth = |errors: &[ValidationError<'_>]| {
        errors
            .iter()
            .map(|error| error.instance_path().as_str().matches('/').count())
            .max()
            .unwrap_or_default()
    };
    let fits = |errors: &[ValidationError<'_>]| {
        !errors.iter().any(|inner| {
            inner.instance_path() == error.instance_path() && matches!(inner.kind(), ValidationErrorKind::Type { .. })
        })
    };
    let closest = context
        .iter()
        .filter(|errors| fits(errors))
        .max_by_key(|errors| (depth(errors), std::cmp::Reverse(errors.len())))
        .or_else(|| context.iter().max_by_key(|errors| depth(errors)));

    match closest {
        Some(errors) if context.iter().any(|errors| fits(errors)) => errors.iter().flat_map(explained).collect(),
        _ => {
            let place = error.instance_path().as_str().trim_start_matches('/').replace('/', ".");
            let last = place.rsplit('.').next().unwrap_or_default().to_owned();
            let kinds: Vec<_> = context
                .iter()
                .flatten()
                .filter_map(|error| match error.kind() {
                    ValidationErrorKind::Type { kind } => Some(article(kind)),
                    _ => None,
                })
                .collect();

            vec![
                Refusal::new(format!("{last} must be {}", kinds.join(" or ")))
                    .at(place)
                    .with_code("type"),
            ]
        }
    }
}

fn shown(value: &Value) -> String {
    value.as_str().map_or_else(|| value.to_string(), str::to_owned)
}

fn article(kind: &TypeKind) -> String {
    let name = |kind: JsonType| match kind {
        JsonType::Array => "a list",
        JsonType::Boolean => "true or false",
        JsonType::Integer => "a whole number",
        JsonType::Null => "empty",
        JsonType::Number => "a number",
        JsonType::Object => "a mapping",
        JsonType::String => "a text",
    };

    match kind {
        TypeKind::Single(kind) => name(*kind).to_owned(),
        TypeKind::Multiple(kinds) => kinds.iter().map(name).collect::<Vec<_>>().join(" or "),
    }
}
