use std::path::Path;

use jiff::ZonedDateTime;
use serde_json::json;

use super::example::example;
use super::{Bindings, Example, Template, bikeshare_data, separate, shared, unwritable};
use crate::Refusal;

/// A bike share in a city: five flows and four models that use every feature of the engine.
pub struct Bikeshare;

static EXAMPLE: Example = example!("bikeshare":
    ".gitignore"
    "connections.yaml"
    "datenstrecke.yaml"
    "flows/demand.yaml"
    "flows/maintenance.yaml"
    "flows/reports.yaml"
    "flows/sources.yaml"
    "flows/triage.yaml"
    "notebooks/explore_demand.py"
    "pyproject.toml"
    "steps/__init__.py"
    "steps/demand.py"
    "steps/maintenance.py"
    "steps/quality.py"
    "tests/fixtures/bike_faults.csv"
    "tests/fixtures/bike_periods.csv"
    "tests/fixtures/bike_periods_labelled.csv"
    "tests/fixtures/bikes.csv"
    "tests/fixtures/reports.json"
    "tests/fixtures/reports_clean.csv"
    "tests/fixtures/reports_unreadable.json"
    "tests/fixtures/stations.csv"
    "tests/fixtures/ticket_features.csv"
    "tests/fixtures/tickets.json"
    "tests/fixtures/trips.csv"
    "tests/fixtures/trips_located.csv"
    "tests/fixtures/trips_rejected.csv"
    "tests/fixtures/trips_valid.csv"
    "tests/fixtures/trips_with_weather.csv"
    "tests/fixtures/weather.csv"
    "tests/fixtures/weather_long.csv"
    "tests/fixtures/weather_wide.csv"
    "tests/maintenance.yaml"
    "tests/reports.yaml"
    "tests/sources.yaml"
    "tests/triage.yaml"
    "uv.lock"
);

impl Template for Bikeshare {
    fn name(&self) -> &'static str {
        "bikeshare"
    }

    fn example(&self) -> &'static Example {
        &EXAMPLE
    }

    fn seed(&self, folder: &Path, uploads: &Path) -> Result<(), Refusal> {
        // The data ends yesterday, so that a new project is up to date.
        let yesterday = ZonedDateTime::now()
            .date()
            .yesterday()
            .map_err(|error| unwritable(folder, error))?;

        bikeshare_data::seed(folder, uploads, yesterday)
    }

    fn connections(&self, folder: &Path) -> Vec<(&'static str, Bindings)> {
        let folder = std::path::absolute(folder).unwrap_or_else(|_| folder.to_path_buf());
        let fleet = |environment: &str| {
            let file = folder.join("fleet").join(format!("{environment}.db"));

            json!({ "type": "database", "url": format!("sqlite:///{}", file.display()) })
        };

        vec![
            ("lake", shared("lake")),
            ("warehouse", separate("warehouse")),
            (
                "fleet",
                Bindings {
                    prod: fleet("prod"),
                    dev: fleet("dev"),
                },
            ),
        ]
    }
}
