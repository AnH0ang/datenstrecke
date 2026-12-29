use laravel::config::Config;
use laravel::config::mail::MailerConfig;
use laravel::foundation::{ApplicationBuilder, Host};
use laravel::http::middleware::{ConvertEmptyStringsToNull, TrimStrings};
use laravel::prelude::*;
use laravel::{Application, model};

use crate::config::{EngineConfig, Network, SignIn, SmtpServer};
use crate::models::User;
use crate::services::identity::{COMPANY, Company, GITLAB, GitLab};
use crate::services::notebooks;
use crate::services::smtp::{SMTP, Smtp};
use crate::{actions, routes, support};

laravel::db::migrations!(fn migrations = "database/migrations");

pub fn configure() -> ApplicationBuilder {
    Application::configure()
        .with_migrations(migrations())
        .with_schema(laravel::db::schema!("database/schema"))
        // Tokens have a guard of their own, see `http::ProjectTokens`.
        .with_auth(|auth, _| {
            auth.session::<model::Users<User>>();
        })
        .with_config(|config, _| {
            config.mail.add_mailer(SMTP, MailerConfig::custom(SMTP));
        })
        .with_services(|app| {
            app.mail()
                .extend(SMTP, async |app, _| Smtp::new(app.config().section::<SmtpServer>()));
            app.instance(support::client());
            app.social()
                .extend(COMPANY, |config| Company::new(config.section::<SignIn>()))
                .extend(GITLAB, |_| GitLab);
        })
        .with_routing(|routing, _| {
            routing
                .web(routes::web::routes)
                .api(routes::api::routes)
                .api_prefix("/api/v1")
                .health("/up");
        })
        .with_middleware(|middleware, config| {
            middleware
                .stateful_api()
                .trust_proxies(&config.section::<Network>().proxies)
                .trust_forwarded_headers(["X-Forwarded-For", "X-Forwarded-Proto"])
                .trust_hosts(hosts(config))
                // The API takes a text as it was sent: a file ends with a line break, a password can end with a
                // space, and an empty text is a value, such as a description that somebody has cleared.
                .remove::<TrimStrings>()
                .remove::<ConvertEmptyStringsToNull>();
        })
        .with_ticks(|ticks, _| {
            ticks
                .every(5.seconds(), actions::workers::speak_up)
                .name("workers")
                .immediately()
                .when(Host::is_worker);
            ticks
                .every(2.seconds(), notebooks::watch)
                .name("watch-notebooks")
                .when(Host::is_server);
            ticks
                .every(15.seconds(), notebooks::bury)
                .name("bury-notebooks")
                .immediately()
                .when(Host::is_server);
        })
        .with_errors(|errors, _| {
            errors.respond(support::rendered);
        })
}

/// The host of the installation, and the names under which its processes call each other: the runtime by its own name,
/// and a notebook the server that has started it.
fn hosts(config: &Config) -> Vec<String> {
    let host = |address: &str| Some(address.parse::<http::Uri>().ok()?.host()?.to_owned());
    let engine = config.section::<EngineConfig>();
    let own = host(&config.app.url)
        .into_iter()
        .flat_map(|host| [format!("*.{host}"), host]);

    own.chain(engine.runtime_url.as_deref().and_then(host))
        .chain([
            engine.runtime_host.clone(),
            config.server.host.clone(),
            "127.0.0.1".to_owned(),
            "localhost".to_owned(),
        ])
        .chain(config.section::<Network>().hosts.iter().cloned())
        .collect()
}

pub fn create() -> Application {
    configure().create()
}
