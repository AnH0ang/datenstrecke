use std::collections::BTreeMap;

use datenstrecke_engine::connections::Connection as Parsed;
use laravel::db;
use laravel::model::create;
use laravel::time::Timestamp;
use serde_json::{Map, Value};

use super::check_name;
use crate::models::{Binding, BindingKind, Connection, Project};
use crate::queries::UPLOADS;
use crate::services::{blocking, folders};
use crate::support::{Detail, Problem};

/// A connection as somebody wrote it down. A binding that is not named stays as it is, and one without settings goes.
pub struct NewConnection {
    pub name: String,
    pub description: String,
    pub bindings: Vec<(BindingKind, Option<Map<String, Value>>)>,
}

impl NewConnection {
    pub async fn save(self, project: &Project) -> laravel::Result<Connection> {
        if self.name == UPLOADS {
            let message = "`project` is built in. Upload files to it instead";
            return Err(Problem::new("reserved_name", message).into());
        }

        check_name(&self.name)?;

        db::transaction(async |_| {
            let connection = Connection::update_or_create(
                Connection::project_id.eq(project.id) & Connection::name.eq(&self.name),
                create!(Connection {
                    description: self.description,
                    ..
                }),
            )
            .await?;

            for (kind, settings) in self.bindings {
                let old = connection
                    .bindings()
                    .filter(Binding::kind.eq(kind))
                    .lock_for_update()
                    .first()
                    .await?;

                match (settings, old) {
                    (Some(settings), old) => {
                        write(project, &connection, kind, settings, old.as_ref()).await?;
                    }
                    (None, Some(old)) => old.delete().await?,
                    (None, None) => {}
                }
            }
            tracing::info!(project = project.slug, connection = connection.name, "connection saved");

            Ok(connection)
        })
        .await
    }
}

async fn write(
    project: &Project,
    connection: &Connection,
    kind: BindingKind,
    mut settings: Map<String, Value>,
    old: Option<&Binding>,
) -> laravel::Result<()> {
    let driver = settings
        .get("type")
        .and_then(Value::as_str)
        .unwrap_or_default()
        .to_owned();

    // A form sends an empty field for a secret that it cannot show...
    if let Some(old) = old.filter(|old| old.driver == driver) {
        for (field, secret) in old.secrets.iter() {
            if settings
                .get(field)
                .is_none_or(|given| given.is_null() || given.as_str() == Some(""))
            {
                settings.insert(field.clone(), secret.clone().into());
            }
        }
    }

    settings.retain(|_, value| !value.is_null());
    let parsed = Parsed::parse(&settings.clone().into()).map_err(|errors| refused(kind, &driver, &errors))?;
    let mut secrets = BTreeMap::new();

    for field in parsed.secrets() {
        if let Some(Value::String(secret)) = settings.remove(*field)
            && !secret.is_empty()
        {
            secrets.insert((*field).to_owned(), secret);
        }
    }

    settings.remove("type");

    if driver == "local" {
        let root = settings.get("root").and_then(Value::as_str).unwrap_or_default();
        settings.insert("root".to_owned(), folder(project, root).await?.into());
    }

    Binding::update_or_create(
        Binding::connection_id.eq(connection.id) & Binding::kind.eq(kind),
        create!(Binding {
            driver,
            config: Value::from(settings),
            secrets,
            tested_at: None::<Timestamp>,
            test_error: "",
            ..
        }),
    )
    .await?;

    Ok(())
}

/// Makes the folder of a `local` connection. Its path is kept relative to the data of the project, which can move.
async fn folder(project: &Project, given: &str) -> laravel::Result<String> {
    let base = project.data_folder();
    // Somebody may have copied the whole path...
    let name = given
        .strip_prefix(&*base.to_string_lossy())
        .unwrap_or(given)
        .trim_matches('/')
        .to_owned();

    blocking(move || {
        std::fs::create_dir_all(folders::below(&base, &name)?)?;

        Ok(name)
    })
    .await
}

fn refused(kind: BindingKind, driver: &str, errors: &[datenstrecke_engine::Refusal]) -> Problem {
    let side = match kind {
        BindingKind::Prod => "prod",
        BindingKind::Dev => "dev",
    };

    if errors.iter().any(|error| error.code == "union_tag_invalid") {
        return Problem::new("unknown_type", format!("Unknown connection type {driver}"));
    }

    let first = errors.first().map_or_else(String::new, |error| error.message.clone());
    let details = errors
        .iter()
        .map(|error| Detail::new(error.code, &error.message, format!("{side}.{}", error.field)));

    Problem::new("invalid_connection", first).with_details(details)
}
