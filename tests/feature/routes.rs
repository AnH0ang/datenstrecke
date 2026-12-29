use laravel::testing::prelude::*;

use crate::support::contract::{described, unnamed};

/// Every operation has a route, and every route is described.
#[laravel::test]
fn the_routes_are_the_ones_that_are_described(app: Application) {
    let mut routes: Vec<_> = app
        .routes()
        .iter()
        .filter_map(|route| Some((route, route.uri.strip_prefix("/api/v1")?)))
        // What answers an address that does not exist.
        .filter(|(_, uri)| !uri.starts_with("/{"))
        .flat_map(|(route, uri)| {
            let methods = route.methods.iter().filter(|method| *method != "HEAD");

            methods
                .map(|method| format!("{method} {}", unnamed(uri)))
                .collect::<Vec<_>>()
        })
        .collect();
    routes.sort();

    let undescribed: Vec<_> = routes.iter().filter(|route| !described().contains(route)).collect();
    assert!(undescribed.is_empty(), "not described: {undescribed:#?}");

    let missing: Vec<_> = described()
        .into_iter()
        .filter(|route| !routes.contains(route))
        .collect();
    assert!(missing.is_empty(), "{} without a route: {missing:#?}", missing.len());
}

/// Everything that is not the API is the Studio, which finds its page itself.
#[laravel::test]
async fn every_other_address_is_the_studio(app: Application) {
    for address in ["/", "/projects/shop/runs", "/sign-in"] {
        app.get(address)
            .await
            .assert_ok()
            .assert_see_html("<div id=\"root\"></div>");
    }

    let missing = app.get("/api/v1/nothing").header("accept", "application/json").await;
    missing.assert_not_found();
    assert_eq!(missing.json()["code"], "not_found");
}

#[laravel::test]
async fn the_contract_can_be_read(app: Application) {
    app.get("/openapi.yaml").await.assert_ok().assert_see("openapi: 3");
}
