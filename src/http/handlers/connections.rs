use laravel::http::NoContent;
use laravel::prelude::*;
use laravel::validation::Sometimes;
use serde::Serialize;
use serde_json::{Map, Value};

use crate::actions::connections::{self, NewConnection, Probe};
use crate::http::middleware::Environment;
use crate::http::resources::ConnectionResource;
use crate::models::{Binding, BindingKind, Connection, Project};
use crate::services::engine::{self, Question};

#[derive(Serialize)]
pub struct Connections {
    connections: Vec<ConnectionResource>,
}

/// The connections of a project, and the datasets on `main` that use them. Of a secret, only the name is shown.
pub async fn index(project: Project) -> laravel::Result<Json<Connections>> {
    let connections = project
        .connections()
        .with(Connection::bindings.query(|bindings| bindings.order_by(Binding::kind.desc())))
        .order_by(Connection::name)
        .get()
        .await?;
    let mut users = project.connection_users().await?;

    Ok(Json(Connections {
        connections: connections
            .iter()
            .map(|connection| ConnectionResource::new(connection, users.remove(&connection.name).unwrap_or_default()))
            .collect(),
    }))
}

#[laravel::input]
#[validate(authenticated)]
pub struct SetConnection {
    #[serde(default)]
    #[validate(max_length(200))]
    description: String,
    /// The settings in an environment. `null` removes them, and what is left out stays as it is.
    prod: Sometimes<Option<Map<String, Value>>>,
    dev: Sometimes<Option<Map<String, Value>>>,
}

/// Defines a connection and its bindings. A secret that is left out keeps its value.
pub async fn update(
    project: Project,
    Params((_, name)): Params<(String, String)>,
    Valid(input): Valid<SetConnection>,
) -> laravel::Result<Json<ConnectionResource>> {
    let given = [(BindingKind::Prod, input.prod), (BindingKind::Dev, input.dev)];
    let connection = NewConnection {
        name,
        description: input.description,
        bindings: given
            .into_iter()
            .filter_map(|(kind, settings)| match settings {
                Sometimes::Present(settings) => Some((kind, settings)),
                Sometimes::Missing => None,
            })
            .collect(),
    };
    let mut connection = connection.save(&project).await?;
    connection
        .load(Connection::bindings.query(|bindings| bindings.order_by(Binding::kind.desc())))
        .await?;
    let used_by = project.connection_users().await?.remove(&connection.name);

    Ok(Json(ConnectionResource::new(&connection, used_by.unwrap_or_default())))
}

/// Deletes a connection with its bindings and secrets, also when datasets still use it.
pub async fn destroy(project: Project, Params((_, name)): Params<(String, String)>) -> laravel::Result<NoContent> {
    find(&project, &name).await?.delete().await?;

    Ok(NoContent)
}

#[laravel::query]
pub struct Place {
    /// A folder, or the start of the name of a table.
    #[default]
    prefix: String,
}

#[derive(Serialize)]
pub struct Listing {
    entries: Value,
}

/// Files and tables of a connection, for the form of a source.
pub async fn browse(
    project: Project,
    Params((_, name)): Params<(String, String)>,
    Environment(environment): Environment,
    Query(place): Query<Place>,
) -> laravel::Result<Json<Listing>> {
    let question = Question::Browse {
        connection: name,
        prefix: place.prefix,
    };
    let answer = engine::answer(project.situation(&environment).await?, question).await?;

    Ok(Json(Listing { entries: answer.value }))
}

#[laravel::input]
#[validate(authenticated)]
pub struct TestConnection {
    kind: BindingKind,
}

/// Lists the root of a connection, and says how that went.
pub async fn test(
    project: Project,
    Params((_, name)): Params<(String, String)>,
    Valid(input): Valid<TestConnection>,
) -> laravel::Result<Json<Probe>> {
    let connection = find(&project, &name).await?;

    Ok(Json(connections::probe(&project, &connection, input.kind).await?))
}

async fn find(project: &Project, name: &str) -> laravel::Result<Connection> {
    project
        .connections()
        .filter(Connection::name.eq(name))
        .first_or_fail()
        .await
}
