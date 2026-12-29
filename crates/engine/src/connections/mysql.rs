use mysql_async::{Opts, OptsBuilder, SslOpts};
use polars::prelude::LazyFrame;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use super::database::names;
use super::databases::{self, mysql};
use super::{Entry, Source};
use crate::Refusal;
use crate::flow::Place;
use crate::python::Python;

/// MySQL, MariaDB, or a service that speaks their protocol.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize, JsonSchema)]
pub struct MySql {
    /// Such as `db.example.com`.
    host: String,
    #[serde(default = "port")]
    port: u16,
    database: String,
    user: String,
    #[serde(default)]
    password: String,
    /// `verified` also checks the certificate of the server.
    #[serde(default)]
    encryption: Encryption,
}

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "snake_case")]
#[schemars(inline)]
enum Encryption {
    #[default]
    Preferred,
    Required,
    Verified,
}

const fn port() -> u16 {
    3306
}

impl MySql {
    /// The ways to connect, the best one first. The driver insists on encryption as soon as it knows about it, so
    /// `preferred` has a second way for a server that has none.
    fn ways(&self) -> Vec<Opts> {
        let encrypted = SslOpts::default()
            .with_danger_accept_invalid_certs(true)
            .with_danger_skip_domain_validation(true);

        match self.encryption {
            Encryption::Preferred => vec![self.options(Some(encrypted)), self.options(None)],
            Encryption::Required => vec![self.options(Some(encrypted))],
            Encryption::Verified => vec![self.options(Some(SslOpts::default()))],
        }
    }

    fn options(&self, encryption: Option<SslOpts>) -> Opts {
        OptsBuilder::default()
            .ip_or_hostname(self.host.clone())
            .tcp_port(self.port)
            .db_name(Some(self.database.clone()))
            .user(Some(self.user.clone()))
            .pass(Some(self.password.clone()))
            .ssl_opts(encryption)
            .into()
    }
}

impl Source for MySql {
    fn identity(&self) -> String {
        format!("mysql://{}:{}/{}", self.host, self.port, self.database)
    }

    fn scan(&self, place: &Place, _: &dyn Python) -> Result<LazyFrame, Refusal> {
        use polars::prelude::IntoLazy;

        Ok(mysql::read(self.ways(), &databases::statement(place, mysql::named)?)?.lazy())
    }

    fn sink(&self, frame: LazyFrame, place: &Place, _: &dyn Python) -> Result<(), Refusal> {
        let (table, replace) = (databases::table(place)?, databases::replaces(place)?);

        mysql::write(self.ways(), &databases::storable(frame)?, table, replace)
    }

    fn browse(&self, prefix: &str, _: &dyn Python) -> Result<Vec<Entry>, Refusal> {
        Ok(databases::entries(
            names(&mysql::read(self.ways(), mysql::TABLES)?)?,
            prefix,
        ))
    }
}
