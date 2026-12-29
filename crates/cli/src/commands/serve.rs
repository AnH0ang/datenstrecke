use std::process::ExitCode;
use std::sync::Arc;

use axum::body::Body;
use axum::extract::{Path, Query, Request, State};
use axum::http::{StatusCode, header};
use axum::middleware::{self, Next};
use axum::response::{IntoResponse, Response};
use axum::routing::get;
use axum::{Json, Router};
use clap::Args;
use datenstrecke_engine::Refusal;
use datenstrecke_engine::local::LocalProject;
use polars::prelude::*;
use serde::Deserialize;
use serde_json::json;
use tokio::io::AsyncReadExt;
use tokio::net::TcpListener;

use super::options::Options;
use crate::python;

/// Answers the Python of notebooks and scripts on this machine, under the addresses that a server has as well.
///
/// The first line on stdout says where, and with which token. It ends when its stdin does.
#[derive(Args)]
pub struct Serve {
    #[command(flatten)]
    options: Options,
}

struct Shared {
    local: LocalProject,
    token: String,
}

impl Serve {
    pub fn run(self) -> Result<ExitCode, Refusal> {
        let failed = |error: std::io::Error| Refusal::new(format!("The engine cannot be reached from here: {error}"));
        let shared = Arc::new(Shared {
            local: self.options.local()?,
            token: uuid::Uuid::new_v4().simple().to_string(),
        });
        let runtime = tokio::runtime::Runtime::new().map_err(failed)?;

        runtime.block_on(async {
            // Nobody but this machine can reach it, and nobody without the token gets an answer.
            let listener = TcpListener::bind(("127.0.0.1", 0)).await.map_err(failed)?;
            let url = format!("http://{}", listener.local_addr().map_err(failed)?);
            println!("{}", json!({ "url": url, "token": shared.token }));

            axum::serve(listener, router(shared))
                .with_graceful_shutdown(async {
                    let mut rest = Vec::new();
                    _ = tokio::io::stdin().read_to_end(&mut rest).await;
                })
                .await
                .map_err(failed)
        })?;

        Ok(ExitCode::SUCCESS)
    }
}

fn router(shared: Arc<Shared>) -> Router {
    Router::new()
        .route("/nodes/{node}/data", get(rows))
        .route("/models/{node}/current", get(model))
        .route("/models/{node}/sample", get(sample))
        .layer(middleware::from_fn_with_state(Arc::clone(&shared), authenticate))
        .with_state(shared)
}

async fn authenticate(State(shared): State<Arc<Shared>>, request: Request, next: Next) -> Response {
    let given = request
        .headers()
        .get(header::AUTHORIZATION)
        .and_then(|value| value.to_str().ok()?.strip_prefix("Bearer "));

    if given == Some(shared.token.as_str()) {
        next.run(request).await
    } else {
        StatusCode::UNAUTHORIZED.into_response()
    }
}

struct Failure(Refusal);

impl From<Refusal> for Failure {
    fn from(refusal: Refusal) -> Self {
        Self(refusal)
    }
}

impl IntoResponse for Failure {
    fn into_response(self) -> Response {
        let body = json!({ "code": self.0.code, "message": self.0.message });

        (StatusCode::UNPROCESSABLE_ENTITY, Json(body)).into_response()
    }
}

#[derive(Deserialize)]
struct In {
    env: Option<String>,
}

impl Shared {
    fn at(&self, environment: In) -> Result<LocalProject, Refusal> {
        match environment.env {
            Some(name) => LocalProject::open(self.local.root(), &name),
            None => Ok(self.local.clone()),
        }
    }
}

/// The current rows of a dataset as Parquet, as they lie in the store.
async fn rows(
    State(shared): State<Arc<Shared>>,
    Path(node): Path<String>,
    Query(environment): Query<In>,
) -> Result<Response, Failure> {
    let local = shared.at(environment)?;
    let manifest = local.snapshot(&node)?;
    let path = manifest
        .rows_path()
        .ok_or_else(|| Refusal::new(format!("{node} is {} and has no rows", manifest.kind.article())))?;
    let content = local.store().files().stream(&path).await?;
    let headers = [
        (header::CONTENT_TYPE, "application/vnd.apache.parquet".to_owned()),
        (header::ETAG, format!("\"{}\"", manifest.fingerprint)),
    ];

    Ok((headers, Body::from_stream(content)).into_response())
}

/// What it takes to load the current version of a model.
async fn model(
    State(shared): State<Arc<Shared>>,
    Path(node): Path<String>,
    Query(environment): Query<In>,
) -> Result<Response, Failure> {
    let local = shared.at(environment)?;
    let manifest = local.snapshot(&node)?;
    let model = manifest
        .model
        .as_ref()
        .ok_or_else(|| Refusal::new(format!("{node} is not a model")))?;
    let body = json!({ "manifest": model, "metrics": manifest.metrics, "tracking": python::tracking(&local)? });

    Ok(Json(body).into_response())
}

/// Some of the rows that a model has learned from, as an Arrow stream. Empty when none were kept.
async fn sample(
    State(shared): State<Arc<Shared>>,
    Path(node): Path<String>,
    Query(environment): Query<In>,
) -> Result<Response, Failure> {
    let local = shared.at(environment)?;
    let manifest = local.snapshot(&node)?;
    let mut written = Vec::new();

    if let Some(mut rows) = local.store().sample(&manifest)? {
        IpcStreamWriter::new(&mut written)
            .finish(&mut rows)
            .map_err(|error| Refusal::new(error.to_string()))?;
    }

    Ok(written.into_response())
}
