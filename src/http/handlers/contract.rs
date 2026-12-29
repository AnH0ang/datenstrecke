use laravel::prelude::*;

/// What the API of this very version takes and answers, in the words of OpenAPI.
pub async fn show() -> impl IntoResponse {
    (
        [("content-type", "application/yaml")],
        include_str!("../../../resources/openapi.yaml"),
    )
}
