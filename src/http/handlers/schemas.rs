//! The JSON Schemas of the file format. They are the same for everybody, and never change while the server runs.

use std::sync::LazyLock;

use bytes::Bytes;
use datenstrecke_engine::schema;
use laravel::prelude::*;
use serde_json::Value;

fn answer(written: &'static LazyLock<Bytes>) -> Response {
    Bytes::clone(written)
        .with_header("content-type", "application/json")
        .with_header("cache-control", "public, max-age=300")
}

fn text(schema: &Value) -> Bytes {
    schema.to_string().into()
}

pub async fn flow() -> Response {
    static FLOW: LazyLock<Bytes> = LazyLock::new(|| text(&schema::flow()));

    answer(&FLOW)
}

pub async fn manifest() -> Response {
    static MANIFEST: LazyLock<Bytes> = LazyLock::new(|| text(&schema::manifest()));

    answer(&MANIFEST)
}

pub async fn connection() -> Response {
    static CONNECTION: LazyLock<Bytes> = LazyLock::new(|| text(&schema::connection()));

    answer(&CONNECTION)
}

pub async fn check() -> Response {
    static CHECK: LazyLock<Bytes> = LazyLock::new(|| text(&schema::check()));

    answer(&CHECK)
}
