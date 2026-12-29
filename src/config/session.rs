use laravel::config::session::{Driver, Session};
use laravel::config::{self, Env};
use laravel::time::ToSpan;

/// Sessions are rows in the database, so that they end at once when somebody signs out or an account is switched off.
#[config::section]
fn session(env: &Env) -> Session {
    Session {
        driver: env.get("SESSION_DRIVER").unwrap_or(Driver::Database),
        // In minutes, as the framework reads it. The default is two weeks without a visit.
        lifetime: env.get("SESSION_LIFETIME").unwrap_or(14 * 24 * 60_i64).minutes().into(),
        cookie: env
            .get("SESSION_COOKIE")
            .unwrap_or_else(|| "datenstrecke_session".to_owned()),
        ..Session::from_env(env)
    }
}
