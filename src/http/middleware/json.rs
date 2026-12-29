use laravel::http::{Next, header, middleware};
use laravel::prelude::*;

/// Answers with JSON, also when nobody asked for it, as every address of the API does.
#[middleware]
pub async fn in_json(mut request: Request, next: Next) -> Response {
    request
        .headers_mut()
        .insert(header::ACCEPT, header::HeaderValue::from_static("application/json"));

    next.run(request).await
}
