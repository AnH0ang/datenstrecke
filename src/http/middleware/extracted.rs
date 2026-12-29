use std::convert::Infallible;

use axum::extract::FromRequestParts;
use laravel::prelude::*;

use super::{Caller, Environment};

/// A handler behind [`super::signed_in`] takes the caller as an argument.
impl<S: Sync> FromRequestParts<S> for Caller {
    type Rejection = StatusCode;

    async fn from_request_parts(parts: &mut http::request::Parts, _: &S) -> Result<Self, Self::Rejection> {
        parts.extensions.get::<Self>().cloned().ok_or(StatusCode::UNAUTHORIZED)
    }
}

/// A handler behind [`super::can`] takes the environment as an argument. Without `?env=` it is empty.
impl<S: Sync> FromRequestParts<S> for Environment {
    type Rejection = Infallible;

    async fn from_request_parts(parts: &mut http::request::Parts, _: &S) -> Result<Self, Self::Rejection> {
        Ok(parts
            .extensions
            .get::<Self>()
            .cloned()
            .unwrap_or_else(|| Self(String::new())))
    }
}
