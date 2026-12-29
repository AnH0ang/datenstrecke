use indexmap::IndexMap;
use jiff::civil;
use jiff::tz::TimeZone;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};
use serde_json::Value;

use crate::Refusal;
use crate::expression::{Moment, Scalar};
use crate::names::listed;
use crate::ops::fields::{ByName, Fixed, Named};

/// `datenstrecke.yaml`
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct Manifest {
    /// The version of the file format.
    #[schemars(extend("const" = 2))]
    pub version: u32,
    #[schemars(regex(pattern = "^[a-z][a-z0-9_-]*$"))]
    pub project: String,
    #[serde(default)]
    pub description: String,
    #[serde(default)]
    #[schemars(with = "ByName<Param>")]
    pub params: IndexMap<String, Param>,
    #[serde(default)]
    pub environments: Environments,
    #[serde(default)]
    #[schemars(with = "ByName<Trigger>")]
    pub triggers: IndexMap<String, Trigger>,
    #[serde(default)]
    pub notify: Option<Notify>,
}

/// A value that expressions read as `${params.name}`.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct Param {
    #[serde(rename = "type")]
    pub kind: Kind,
    #[schemars(with = "Fixed")]
    pub default: Value,
    #[serde(default)]
    pub description: String,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "snake_case")]
pub enum Kind {
    String,
    Int,
    Float,
    Bool,
    Date,
    Datetime,
}

/// Other values of the parameters, by environment. Every branch is `dev`.
#[derive(Clone, Debug, Default, Serialize, Deserialize, JsonSchema)]
#[serde(default, deny_unknown_fields)]
pub struct Environments {
    pub prod: Overrides,
    pub dev: Overrides,
}

#[derive(Clone, Debug, Default, Serialize, Deserialize, JsonSchema)]
#[serde(default, deny_unknown_fields)]
pub struct Overrides {
    pub params: IndexMap<String, Value>,
}

/// Builds datasets at certain times.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct Trigger {
    /// Five fields, such as `0 5 * * 1`.
    #[schemars(regex(pattern = r"^\s*(\S+\s+){4}\S+\s*$"))]
    pub cron: String,
    #[serde(default = "utc")]
    pub timezone: String,
    /// The datasets to build.
    #[schemars(with = "Vec<Named>", length(min = 1))]
    pub build: Vec<String>,
    #[serde(default)]
    pub params: IndexMap<String, Value>,
}

fn utc() -> String {
    "UTC".to_owned()
}

/// Who is told about a run.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct Notify {
    pub when: Vec<Event>,
    /// Names of channels, which are configured on the server.
    pub to: Vec<String>,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "snake_case")]
pub enum Event {
    RunFailed,
    RunSucceeded,
    CheckFailed,
    ApprovalWaiting,
}

impl Param {
    /// A value from YAML, from the command line or from a request as the type of the parameter.
    pub fn parse(&self, value: &Value) -> Result<Scalar, Refusal> {
        let text = value.as_str().map_or_else(|| value.to_string(), str::to_owned);
        let found = match self.kind {
            Kind::String => Some(Scalar::Text(text.clone())),
            Kind::Int => value.as_i64().or_else(|| text.trim().parse().ok()).map(Scalar::Integer),
            Kind::Float => value.as_f64().or_else(|| text.trim().parse().ok()).map(Scalar::Float),
            Kind::Bool => text.to_lowercase().parse().ok().map(Scalar::Bool),
            Kind::Date => text
                .get(..10)
                .and_then(|day| day.parse::<civil::Date>().ok())
                .map(|day| Scalar::Date(Moment::Day(day.to_string()))),
            Kind::Datetime => text
                .parse::<civil::DateTime>()
                .ok()
                .map(|time| Scalar::Date(Moment::Time(time.strftime("%Y-%m-%dT%H:%M:%S%.f").to_string()))),
        };

        found.ok_or_else(|| {
            let kind = serde_json::to_value(self.kind).unwrap_or_default();

            Refusal::new(format!("{text} is not a {}", kind.as_str().unwrap_or_default()))
        })
    }
}

impl Manifest {
    /// What the shape of the file does not say.
    pub fn problems(&self) -> Vec<Refusal> {
        let params = self
            .params
            .iter()
            .filter_map(|(name, param)| Some(param.parse(&param.default).err()?.at(format!("params.{name}.default"))));
        let zones = self
            .triggers
            .iter()
            .filter(|(_, trigger)| TimeZone::get(&trigger.timezone).is_err())
            .map(|(name, trigger)| {
                Refusal::new(format!("Unknown time zone {}", trigger.timezone)).at(format!("triggers.{name}.timezone"))
            });

        params.chain(zones).collect()
    }

    /// The parameters of a run: defaults, then the environment, then what the caller gives.
    pub fn values(
        &self,
        environment: &str,
        given: &IndexMap<String, Value>,
    ) -> Result<IndexMap<String, Scalar>, Refusal> {
        let mut unknown: Vec<_> = given.keys().filter(|name| !self.params.contains_key(*name)).collect();

        if !unknown.is_empty() {
            unknown.sort_unstable();

            return Err(Refusal::new(format!("Unknown parameter {}", listed(&unknown))).at("params"));
        }

        let overrides = if environment == "prod" {
            &self.environments.prod.params
        } else {
            &self.environments.dev.params
        };

        self.params
            .iter()
            .map(|(name, param)| {
                let value = given
                    .get(name)
                    .or_else(|| overrides.get(name))
                    .unwrap_or(&param.default);

                Ok((
                    name.clone(),
                    param.parse(value).map_err(|error| error.at(format!("params.{name}")))?,
                ))
            })
            .collect()
    }
}

#[cfg(test)]
mod tests {
    use serde_json::json;

    use super::*;

    fn manifest(more: Value) -> Result<Manifest, Vec<Refusal>> {
        let mut whole = json!({ "version": 2, "project": "shop" });
        whole.as_object_mut().unwrap().extend(more.as_object().unwrap().clone());

        crate::shape::read(&whole)
    }

    #[test]
    fn the_caller_wins_over_the_environment_and_the_environment_over_the_default() {
        let manifest = manifest(json!({
            "params": {
                "limit": { "type": "int", "default": 5 }, "start": { "type": "date", "default": "2026-01-31" },
                "name": { "type": "string", "default": "x" },
            },
            "environments": { "prod": { "params": { "limit": 9, "name": "prod" } } },
        }))
        .unwrap();
        let given = IndexMap::from([("name".to_owned(), json!("mine"))]);
        let values = manifest.values("prod", &given).unwrap();

        assert_eq!(values["limit"], Scalar::Integer(9));
        assert_eq!(values["name"], Scalar::Text("mine".into()));
        assert_eq!(values["start"], Scalar::Date(Moment::Day("2026-01-31".into())));
        assert_eq!(
            manifest.values("feature", &IndexMap::new()).unwrap()["limit"],
            Scalar::Integer(5)
        );

        let unknown = IndexMap::from([("limt".to_owned(), json!(1))]);
        assert_eq!(
            manifest.values("prod", &unknown).unwrap_err().message,
            "Unknown parameter limt"
        );
    }

    #[test]
    fn what_the_shape_does_not_say_is_found_too() {
        let manifest = manifest(json!({
            "params": { "limit": { "type": "int", "default": "many" } },
            "triggers": { "nightly": { "cron": "0 5 * * 1", "timezone": "Mars/Base", "build": ["orders"] } },
        }))
        .unwrap();
        let found: Vec<_> = manifest
            .problems()
            .into_iter()
            .map(|problem| (problem.field, problem.message))
            .collect();

        assert_eq!(
            found,
            [
                ("params.limit.default".to_owned(), "many is not a int".to_owned()),
                (
                    "triggers.nightly.timezone".to_owned(),
                    "Unknown time zone Mars/Base".to_owned()
                ),
            ]
        );
    }

    #[test]
    fn an_error_says_what_is_wrong_in_plain_words() {
        let found =
            manifest(json!({ "colour": 1, "triggers": { "x": { "cron": "daily", "build": [] } } })).unwrap_err();
        let found: Vec<_> = found
            .into_iter()
            .map(|error| format!("{}: {}", error.field, error.message))
            .collect();

        assert!(found.contains(&"colour: Unknown field colour".to_owned()), "{found:?}");
        assert!(
            found.contains(&"triggers.x.build: build is empty. Give at least one".to_owned()),
            "{found:?}"
        );
    }
}
