//! The REST API that a Python process works with. Everything needs the token that the process got when it was started.

use std::collections::HashMap;
use std::sync::{Arc, Mutex};
use std::time::Duration;

use axum::body::Body;
use axum::extract::{Path, Request, State};
use axum::http::{StatusCode, header};
use axum::middleware::{self, Next};
use axum::response::{IntoResponse, Response};
use axum::routing::{get, post};
use axum::{Json, Router};
use futures_util::TryStreamExt;
use tokio::io::AsyncWriteExt;
use tokio_util::io::ReaderStream;

use crate::errand::{Job, Reply};
use crate::worker::Desk;

/// How long a process waits for something to do before it asks again.
const PATIENCE: Duration = Duration::from_secs(25);

/// What the API knows: which job lies on the desk of which worker, by the token of the worker.
#[derive(Default)]
pub struct Shared {
    desks: Mutex<HashMap<String, Arc<Desk>>>,
}

impl Shared {
    pub fn open(&self, token: &str, desk: Arc<Desk>) {
        if let Ok(mut desks) = self.desks.lock() {
            desks.insert(token.to_owned(), desk);
        }
    }

    pub fn close(&self, token: &str) {
        if let Ok(mut desks) = self.desks.lock() {
            desks.remove(token);
        }
    }

    fn desk(&self, token: &str) -> Option<Arc<Desk>> {
        self.desks.lock().ok()?.get(token).cloned()
    }
}

pub fn router(shared: Arc<Shared>) -> Router {
    Router::new()
        .route("/errands/next", get(next))
        .route("/errands/{errand}/tables/{table}", get(fetch).put(store))
        .route("/errands/{errand}/answer", post(answer))
        .layer(middleware::from_fn_with_state(shared, authenticate))
        // Rows have any size. They go to a file while they come in.
        .layer(axum::extract::DefaultBodyLimit::disable())
}

/// Finds the desk of whoever asks. There is no other way to anything here.
async fn authenticate(State(shared): State<Arc<Shared>>, mut request: Request, next: Next) -> Response {
    let token = request
        .headers()
        .get(header::AUTHORIZATION)
        .and_then(|value| value.to_str().ok());

    match token
        .and_then(|token| token.strip_prefix("Bearer "))
        .and_then(|token| shared.desk(token))
    {
        Some(desk) => {
            request.extensions_mut().insert(desk);
            next.run(request).await
        }
        None => StatusCode::UNAUTHORIZED.into_response(),
    }
}

type Mine = axum::Extension<Arc<Desk>>;

async fn next(axum::Extension(desk): Mine) -> Response {
    match tokio::time::timeout(PATIENCE, desk.take()).await {
        Ok(job) => Json(&job.told).into_response(),
        Err(_) => StatusCode::NO_CONTENT.into_response(),
    }
}

fn job_of(desk: &Desk, errand: &str) -> Result<Arc<Job>, StatusCode> {
    desk.job().filter(|job| job.id == errand).ok_or(StatusCode::NOT_FOUND)
}

async fn fetch(
    axum::Extension(desk): Mine,
    Path((errand, table)): Path<(String, String)>,
) -> Result<Response, StatusCode> {
    let path = job_of(&desk, &errand)?.input(&table).ok_or(StatusCode::NOT_FOUND)?;
    let file = tokio::fs::File::open(path).await.map_err(|_| StatusCode::NOT_FOUND)?;
    let size = file
        .metadata()
        .await
        .map_err(|_| StatusCode::INTERNAL_SERVER_ERROR)?
        .len();
    let body = Body::from_stream(ReaderStream::with_capacity(file, 1024 * 1024));

    Ok((
        [
            (header::CONTENT_TYPE, "application/vnd.apache.arrow.file"),
            (header::CONTENT_LENGTH, &size.to_string()),
        ],
        body,
    )
        .into_response())
}

async fn store(
    axum::Extension(desk): Mine,
    Path((errand, table)): Path<(String, String)>,
    body: Body,
) -> Result<StatusCode, StatusCode> {
    let broken = |_| StatusCode::INTERNAL_SERVER_ERROR;
    let path = job_of(&desk, &errand)?
        .output(&table)
        .ok_or(StatusCode::UNPROCESSABLE_ENTITY)?;
    let mut file = tokio::fs::File::create(path).await.map_err(broken)?;
    let mut parts = body.into_data_stream();

    while let Some(part) = parts.try_next().await.map_err(|_| StatusCode::BAD_REQUEST)? {
        file.write_all(&part).await.map_err(broken)?;
    }

    file.flush().await.map_err(broken)?;

    Ok(StatusCode::CREATED)
}

async fn answer(
    axum::Extension(desk): Mine,
    Path(errand): Path<String>,
    Json(reply): Json<Reply>,
) -> Result<StatusCode, StatusCode> {
    if desk.finish(&errand).ok_or(StatusCode::NOT_FOUND)?.answer(reply) {
        Ok(StatusCode::NO_CONTENT)
    } else {
        Err(StatusCode::CONFLICT)
    }
}
