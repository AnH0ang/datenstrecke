use laravel::http::client::Client;
use laravel::http::client::reqwest::redirect::Policy;

/// The client for all requests to other servers.
///
/// It follows no redirect to another host. The keys in a request are meant for the host that somebody has named, and
/// an installation can limit which ones those are.
pub fn client() -> Client {
    Client::new().configure_transport(|transport| {
        transport.redirect(Policy::custom(|attempt| {
            let from = attempt.previous().last().and_then(|address| address.host_str());

            if from == attempt.url().host_str() && attempt.previous().len() <= 10 {
                attempt.follow()
            } else {
                attempt.stop()
            }
        }))
    })
}
