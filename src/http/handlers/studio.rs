use laravel::prelude::*;
use laravel::view::View;

/// The page of the Studio, whatever the address below it. The Studio finds out itself what to show there.
pub async fn show() -> View {
    // It names the newest files, so an old copy of it would ask for files that are gone.
    view("studio", data! {}).with_header("cache-control", "no-cache")
}
