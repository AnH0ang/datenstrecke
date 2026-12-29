//! The server's side of MLflow: the alias that follows a pointer. Training logs from the Python of the project.

use laravel::http::client;
use laravel::prelude::*;
use serde_json::json;

use crate::config::Mlflow;

/// An alias allows letters, digits, `_` and `-`, and a branch can have more in its name.
fn alias_of(environment: &str) -> String {
    environment
        .chars()
        .map(|char| {
            if char.is_ascii_alphanumeric() || "_-".contains(char) {
                char
            } else {
                '-'
            }
        })
        .collect()
}

pub async fn set_alias(project: &str, model: &str, environment: &str, version: &str) -> laravel::Result<()> {
    let address = laravel::config().section::<Mlflow>().tracking_uri.clone();

    // A folder or a database has no server that could be asked, and nobody looks for aliases there.
    if !address.starts_with("http") {
        return Ok(());
    }

    client::post(format!("{address}/api/2.0/mlflow/registered-models/alias"))
        .header("X-MLFLOW-WORKSPACE", project)
        .timeout(10.seconds())
        .json(json!({ "name": model, "alias": alias_of(environment), "version": version }))
        .ensure_successful()
        .await?;

    Ok(())
}
