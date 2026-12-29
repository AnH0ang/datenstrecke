use std::borrow::Cow;

use laravel::errors::{self, Status};
use laravel::prelude::*;
use laravel::validation::InvalidInput;
use serde::{Deserialize, Serialize};
use serde_json::json;

/// A request that cannot be done, for a reason that the person who asked should know.
#[derive(Clone, Debug, thiserror::Error, Status)]
#[error("{0}")]
pub enum Problem {
    /// A rule of the domain was broken.
    #[status(422)]
    Refused(Reason),
    /// Somebody else was faster. The request can work after another look at what is there now.
    #[status(409)]
    Conflict(Reason),
    #[status(403)]
    Forbidden(Reason),
    /// What the address names is not there.
    #[status(404)]
    Missing(Reason),
    /// Something that the server needs does not answer.
    #[status(503)]
    Unavailable(Reason),
}

/// The message is written for a person, and the code for programs.
#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Reason {
    pub code: Cow<'static, str>,
    pub message: String,
    pub details: Vec<Detail>,
}

/// One of several things that are wrong, such as each file with a conflict.
#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Detail {
    pub code: String,
    pub message: String,
    pub subject: Option<String>,
}

impl Problem {
    pub fn new(code: impl Into<Cow<'static, str>>, message: impl Into<String>) -> Self {
        Self::Refused(Reason::new(code, message))
    }

    pub fn conflict(code: &'static str, message: impl Into<String>) -> Self {
        Self::Conflict(Reason::new(code, message))
    }

    pub fn forbidden(message: impl Into<String>) -> Self {
        Self::Forbidden(Reason::new("forbidden", message))
    }

    pub fn missing(code: &'static str, message: impl Into<String>) -> Self {
        Self::Missing(Reason::new(code, message))
    }

    pub fn unavailable(code: &'static str, message: impl Into<String>) -> Self {
        Self::Unavailable(Reason::new(code, message))
    }

    /// What another process of the application has answered.
    pub fn of(status: StatusCode, reason: Reason) -> Self {
        match status {
            StatusCode::CONFLICT => Self::Conflict(reason),
            StatusCode::FORBIDDEN => Self::Forbidden(reason),
            StatusCode::NOT_FOUND => Self::Missing(reason),
            StatusCode::SERVICE_UNAVAILABLE => Self::Unavailable(reason),
            _ => Self::Refused(reason),
        }
    }

    #[must_use]
    pub fn with_details(mut self, details: impl IntoIterator<Item = Detail>) -> Self {
        match &mut self {
            Self::Refused(reason)
            | Self::Conflict(reason)
            | Self::Forbidden(reason)
            | Self::Missing(reason)
            | Self::Unavailable(reason) => reason.details.extend(details),
        }

        self
    }

    pub fn reason(&self) -> &Reason {
        match self {
            Self::Refused(reason)
            | Self::Conflict(reason)
            | Self::Forbidden(reason)
            | Self::Missing(reason)
            | Self::Unavailable(reason) => reason,
        }
    }
}

impl Reason {
    fn new(code: impl Into<Cow<'static, str>>, message: impl Into<String>) -> Self {
        Self {
            code: code.into(),
            message: message.into(),
            details: Vec::new(),
        }
    }
}

impl std::fmt::Display for Reason {
    fn fmt(&self, formatter: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        formatter.write_str(&self.message)
    }
}

impl Detail {
    pub fn new(code: impl Into<String>, message: impl Into<String>, subject: impl Into<Option<String>>) -> Self {
        Self {
            code: code.into(),
            message: message.into(),
            subject: subject.into(),
        }
    }
}

/// Gives every JSON error a stable code next to Laravel's `message` and `errors`.
pub fn rendered(response: Response, error: &laravel::Error, request: &Request) -> Response {
    // The addresses that start a session belong to the pages, whose errors are pages too...
    if !request.expects_json() && !request.path().starts_with("/api/") {
        return response;
    }

    let status = response.status();
    let mut body = json!({ "code": code_of(status), "message": errors::public_message(error) });

    if let Some(problem) = error.downcast_ref::<Problem>() {
        body = json!(problem.reason());
    } else if let Some(invalid) = error.downcast_ref::<InvalidInput>() {
        body["errors"] = json!(invalid.errors());
    }

    response.with_body(Json(body))
}

fn code_of(status: StatusCode) -> &'static str {
    match status {
        StatusCode::UNAUTHORIZED => "unauthenticated",
        StatusCode::FORBIDDEN => "forbidden",
        StatusCode::NOT_FOUND => "not_found",
        StatusCode::TOO_MANY_REQUESTS => "throttled",
        status if status.is_server_error() => "server_error",
        _ => "invalid",
    }
}
