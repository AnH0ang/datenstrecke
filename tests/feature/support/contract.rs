//! Compares what the application answers with `resources/openapi.yaml`, from which the client of the Studio is made.

use std::sync::LazyLock;

use datenstrecke_engine::document::Document;
use laravel::testing::TestResponse;
use serde_json::{Map, Value, json};

pub static CONTRACT: LazyLock<Value> = LazyLock::new(|| {
    let text = std::fs::read_to_string(concat!(env!("CARGO_MANIFEST_DIR"), "/resources/openapi.yaml")).unwrap();
    let mut contract = Document::parse(&text)
        .unwrap_or_else(|error| panic!("line {}: {}", error.line, error.message))
        .value();
    strict(&mut contract);

    contract
});

/// `OpenAPI` 3.0 as a JSON Schema: `nullable` becomes a type, and a field that nobody has described is an error.
fn strict(value: &mut Value) {
    let Value::Object(entries) = value else {
        if let Value::Array(items) = value {
            items.iter_mut().for_each(strict);
        }

        return;
    };
    entries.values_mut().for_each(strict);

    if entries.contains_key("properties")
        && !entries.contains_key("additionalProperties")
        && entries.get("type") == Some(&json!("object"))
    {
        entries.insert("additionalProperties".to_owned(), json!(false));
    }

    if entries.remove("nullable") == Some(json!(true)) {
        let whole = Value::Object(std::mem::take(entries));
        entries.insert("anyOf".to_owned(), json!([whole, { "type": "null" }]));
    }
}

fn operation(name: &str) -> &'static Value {
    let mut operations = CONTRACT["paths"]
        .as_object()
        .unwrap()
        .values()
        .flat_map(|path| path.as_object().unwrap().values());

    operations
        .find(|operation| operation["operationId"] == name)
        .unwrap_or_else(|| panic!("no operation {name}"))
}

pub trait Fits {
    /// Checks the status and the body against what is written about an operation.
    fn assert_fits(&self, name: &str) -> &Self;
}

impl Fits for TestResponse {
    #[track_caller]
    fn assert_fits(&self, name: &str) -> &Self {
        let status = self.status().as_u16().to_string();
        let expected = &operation(name)["responses"][&status];
        assert!(
            !expected.is_null(),
            "{name} says nothing about {status}: {}",
            String::from_utf8_lossy(self.bytes())
        );
        let schema = &expected["content"]["application/json"]["schema"];

        if schema.is_null() {
            return self;
        }

        let whole = json!({ "allOf": [schema], "components": CONTRACT["components"] });
        let validator = jsonschema::validator_for(&whole).unwrap();
        let body = self.json();
        let errors: Vec<_> = validator
            .iter_errors(&body)
            .map(|error| format!("{}: {error}", error.instance_path()))
            .collect();
        assert!(
            errors.is_empty(),
            "{name} answers differently than described:\n{}",
            errors.join("\n")
        );

        self
    }
}

/// Method and address of every operation, with the names of the parameters left out.
pub fn described() -> Vec<String> {
    let paths = CONTRACT["paths"].as_object().unwrap().iter();
    let mut found: Vec<_> = paths
        .flat_map(|(path, methods): (&String, &Value)| {
            let methods: &Map<String, Value> = methods.as_object().unwrap();

            methods
                .keys()
                .map(|method| format!("{} {}", method.to_uppercase(), unnamed(path)))
                .collect::<Vec<_>>()
        })
        .collect();
    found.sort();

    found
}

pub fn unnamed(path: &str) -> String {
    let segments = path
        .split('/')
        .map(|segment| if segment.starts_with('{') { "{}" } else { segment });

    segments.collect::<Vec<_>>().join("/")
}
