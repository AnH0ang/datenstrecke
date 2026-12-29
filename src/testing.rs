use std::sync::Once;

use git2::ConfigLevel;
use std::sync::LazyLock;

use laravel::Application;
use laravel::foundation::ApplicationBuilder;
use laravel::str::Uuid;

/// Create a fresh application for tests, reading `.env.testing` or `.env` with the overrides below.
pub fn create() -> Application {
    configure().create()
}

/// The files of the tests go with the process. Every test has a project of its own in here.
static FILES: LazyLock<tempfile::TempDir> = LazyLock::new(|| {
    tempfile::Builder::new()
        .prefix("datenstrecke-tests-")
        .tempdir()
        .expect("a folder for the tests")
});

pub fn configure() -> ApplicationBuilder {
    static GIT: Once = Once::new();
    GIT.call_once(without_settings_of_git);
    let folder = |name: &str| FILES.path().join(name).to_string_lossy().into_owned();

    crate::configure()
        .for_testing(env!("CARGO_MANIFEST_DIR"))
        .with_envs([
            ("APP_ENV", "testing"),
            ("APP_DEBUG", "true"),
            ("BCRYPT_ROUNDS", "4"),
            ("BROADCAST_CONNECTION", "discard"),
            ("CACHE_STORE", "memory"),
            ("FEATURE_STORE", "memory"),
            ("INERTIA_SSR", "false"),
            ("MAIL_MAILER", "log"),
            ("OTEL_SDK_DISABLED", "true"),
            ("QUEUE_CONNECTION", "sync"),
            ("SESSION_DRIVER", "memory"),
            ("SMS_SENDER", "log"),
            ("WORKFLOW_STORE", "memory"),
        ])
        .with_envs([
            ("DATENSTRECKE_STORE", folder("store")),
            ("DATENSTRECKE_REPOS", folder("repos")),
            ("DATENSTRECKE_DATA", folder("data")),
            // This one stays, because Python and MLflow keep in it what takes them a minute to make.
            (
                "DATENSTRECKE_ENVIRONMENTS",
                concat!(env!("CARGO_MANIFEST_DIR"), "/target/test-environments").to_owned(),
            ),
        ])
        // A database of its own for each test, because two that create the same one get in each other's way.
        .with_env(
            "MLFLOW_TRACKING_URI",
            format!("sqlite:///{}", folder(&format!("mlflow-{}.db", Uuid::now_v7()))),
        )
        .refresh_database()
}

/// A container has no settings for git, and a developer has some. The tests see what the container sees.
fn without_settings_of_git() {
    for level in [ConfigLevel::Global, ConfigLevel::XDG, ConfigLevel::System] {
        // SAFETY: this runs once, before anything of git is used.
        #[expect(unsafe_code)]
        unsafe { git2::opts::set_search_path(level, "") }.expect("an empty path is valid");
    }
}
