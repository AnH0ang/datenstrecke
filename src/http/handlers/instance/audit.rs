use laravel::pagination::CursorPaginator;
use laravel::prelude::*;

use crate::http::handlers::audit::AuditFilters;
use crate::models::AuditEntry;

/// The audit log of the instance and of every project, the newest entry first.
pub async fn index(Query(filters): Query<AuditFilters>) -> laravel::Result<Json<CursorPaginator<AuditEntry>>> {
    let page = AuditEntry::log(None, &filters.search)
        .cursor_paginate(filters.limit.into())
        .await?;

    Ok(Json(page.with_query_string()))
}
