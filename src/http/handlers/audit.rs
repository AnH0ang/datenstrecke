use laravel::http::Download;
use laravel::pagination::CursorPaginator;
use laravel::prelude::*;
use laravel::stream::StreamExt;

use crate::models::{AuditEntry, Project};

#[laravel::query]
pub struct AuditFilters {
    /// Part of a principal, an operation or a target.
    #[default]
    pub search: String,
    #[default = 50]
    #[validate(between(1, 200))]
    pub limit: u32,
}

/// The audit log of a project, the newest entry first. It also holds what was refused or has failed.
pub async fn index(
    project: Project,
    Query(filters): Query<AuditFilters>,
) -> laravel::Result<Json<CursorPaginator<AuditEntry>>> {
    let page = AuditEntry::log(Some(&project), &filters.search)
        .cursor_paginate(filters.limit.into())
        .await?;

    Ok(Json(page.with_query_string()))
}

/// The log of a project as JSON lines, the oldest entry first. It is read in pages while it is sent.
pub async fn export(project: Project) -> Download {
    let lines = AuditEntry::query()
        .filter(AuditEntry::project.eq(&project.slug))
        .lazy_by_id(500)
        .map(|entry| -> laravel::Result<String> { Ok(format!("{}\n", serde_json::to_string(&entry?)?)) });

    Download::try_stream(format!("{}-audit.jsonl", project.slug), lines).content_type("application/x-ndjson")
}
