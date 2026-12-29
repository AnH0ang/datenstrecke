use polars::prelude::*;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use super::databases::{self, postgres, sqlite};
use super::{Entry, Source};
use crate::Refusal;
use crate::flow::Place;
use crate::python::Python;

/// PostgreSQL or SQLite.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize, JsonSchema)]
pub struct Database {
    /// Such as `postgresql://user@host:5432/name`, without the password.
    url: String,
    #[serde(default)]
    password: String,
}

enum Engine {
    Postgres,
    Sqlite,
}

impl Database {
    fn engine(&self) -> Result<Engine, Refusal> {
        match self.url.split(':').next().unwrap_or_default() {
            "postgresql" | "postgres" => Ok(Engine::Postgres),
            "sqlite" => Ok(Engine::Sqlite),
            other => Err(Refusal::new(format!(
                "There is no driver for {other}. An address starts with postgresql: or sqlite:, and other databases have \
                 a type of their own"
            ))
            .at("connection")),
        }
    }

    fn read(&self, statement: &str) -> Result<DataFrame, Refusal> {
        match self.engine()? {
            Engine::Postgres => postgres::read(&self.url, &self.password, statement),
            Engine::Sqlite => sqlite::read(&self.url, statement),
        }
    }
}

impl Source for Database {
    fn identity(&self) -> String {
        self.url.clone()
    }

    fn scan(&self, place: &Place, _: &dyn Python) -> Result<LazyFrame, Refusal> {
        let named = match self.engine()? {
            Engine::Postgres => postgres::named,
            Engine::Sqlite => sqlite::named,
        };

        Ok(self.read(&databases::statement(place, named)?)?.lazy())
    }

    fn sink(&self, frame: LazyFrame, place: &Place, _: &dyn Python) -> Result<(), Refusal> {
        let (table, replace) = (databases::table(place)?, databases::replaces(place)?);
        let frame = databases::storable(frame)?;

        match self.engine()? {
            Engine::Postgres => postgres::write(&self.url, &self.password, frame, table, replace),
            Engine::Sqlite => sqlite::write(&self.url, &frame, table, replace),
        }
    }

    fn browse(&self, prefix: &str, _: &dyn Python) -> Result<Vec<Entry>, Refusal> {
        let tables = match self.engine()? {
            Engine::Postgres => postgres::TABLES,
            Engine::Sqlite => sqlite::TABLES,
        };

        Ok(databases::entries(names(&self.read(tables)?)?, prefix))
    }
}

/// The texts of the column `name`.
pub fn names(tables: &DataFrame) -> PolarsResult<Vec<String>> {
    Ok(tables
        .column("name")?
        .str()?
        .iter()
        .flatten()
        .map(str::to_owned)
        .collect())
}
