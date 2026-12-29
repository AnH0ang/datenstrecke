use std::path::PathBuf;

use laravel::config::Section;
use laravel::time::ExactDuration;

/// Where the server keeps files. Relative paths start at the folder of the application.
#[derive(Clone, Debug, Section)]
pub struct Paths {
    /// Snapshots and logs, as a folder or a URL such as `s3://bucket/prefix`. Only workers write here.
    #[env("DATENSTRECKE_STORE", default = "storage/app/store")]
    pub store: String,

    /// Bare repositories, and one read-only checkout per commit.
    #[env("DATENSTRECKE_REPOS", default = "storage/app/repos")]
    pub repositories: PathBuf,

    /// The only place that uploads and `local` connections can point to.
    #[env("DATENSTRECKE_DATA", default = "storage/app/data")]
    pub data: PathBuf,

    /// The Python environments of projects, by the hash of their lockfile.
    #[env("DATENSTRECKE_ENVIRONMENTS", default = "storage/app/environments")]
    pub environments: PathBuf,

    /// The folder with the Python package that comes with the server. Projects import it from here.
    #[env("DATENSTRECKE_PACKAGE", default = "python")]
    pub package: PathBuf,
}

/// Who may stand between a browser and this process.
#[derive(Clone, Debug, Section)]
pub struct Network {
    /// The proxies whose `X-Forwarded-*` headers count. Usually only the proxy reaches the server, and it does so from
    /// a private network.
    #[env("TRUSTED_PROXIES", separator = ",", default = private_networks())]
    pub proxies: Vec<String>,

    /// Host names besides the one in `APP_URL` and the one of the runtime, such as the name of a pod.
    #[env("TRUSTED_HOSTS", separator = ",")]
    pub hosts: Vec<String>,
}

fn private_networks() -> Vec<String> {
    [
        "127.0.0.0/8",
        "10.0.0.0/8",
        "172.16.0.0/12",
        "192.168.0.0/16",
        "::1/128",
        "fc00::/7",
    ]
    .map(str::to_owned)
    .to_vec()
}

/// How the engine is run.
#[derive(Clone, Debug, Section)]
pub struct EngineConfig {
    /// The address of the process that runs previews, checks and notebooks. Without one, this process does it.
    #[env("DATENSTRECKE_RUNTIME_URL")]
    pub runtime_url: Option<String>,

    /// The name under which the proxy reaches the notebooks of this process.
    #[env("DATENSTRECKE_RUNTIME_HOST", default = "127.0.0.1")]
    pub runtime_host: String,

    /// One Python for every project, in the place of an environment from each lockfile. For development and tests.
    #[env("DATENSTRECKE_PYTHON")]
    pub python: Option<PathBuf>,

    /// How many Python processes wait for the next step of a project, with their imports done.
    #[env("DATENSTRECKE_SPARE_INTERPRETERS", default = 1)]
    pub spares: usize,

    /// Tasks that run at the same time in one process of the runtime.
    #[env("DATENSTRECKE_RUNTIME_TASKS", default = 8)]
    pub tasks: usize,

    /// How long somebody waits for a preview. The first one of a project may install its environment.
    #[env("DATENSTRECKE_PATIENCE", seconds, default = 120)]
    pub patience: ExactDuration,
}

/// Passwords are for development and for installations without an identity provider. There, anybody can sign up.
#[derive(Clone, Debug, Section)]
pub struct SignIn {
    #[env("DATENSTRECKE_PASSWORD_SIGN_IN", default = false)]
    pub password: bool,

    /// The provider of the company. Only its groups count, and only its addresses can be vouched for.
    #[env("OIDC_SERVER_URL")]
    pub oidc_url: Option<String>,

    #[env("OIDC_NAME", default = "Single sign-on")]
    pub oidc_name: String,

    #[env("OIDC_GROUP_CLAIM", default = "groups")]
    pub oidc_group_claim: String,

    /// For a provider that never says that an address is verified, such as Microsoft Entra ID.
    #[env("OIDC_EMAIL_VERIFIED", default = false)]
    pub oidc_email_verified: bool,
}

/// The first person who administers the instance.
#[derive(Clone, Debug, Section)]
pub struct Administrator {
    #[env("DATENSTRECKE_ADMIN_EMAIL", default = "")]
    pub email: String,

    #[env("DATENSTRECKE_ADMIN_PASSWORD", default = "")]
    pub password: String,
}

#[derive(Clone, Debug, Section)]
pub struct Mlflow {
    #[env("MLFLOW_TRACKING_URI", default = "http://localhost:5000")]
    pub tracking_uri: String,
}

/// The mail server that `MAIL_MAILER=smtp` sends through.
#[derive(Clone, Section)]
pub struct SmtpServer {
    #[env("MAIL_HOST", default = "localhost")]
    pub host: String,

    #[env("MAIL_PORT", default = 587)]
    pub port: u16,

    #[env("MAIL_USERNAME")]
    pub username: Option<String>,

    #[env("MAIL_PASSWORD", default = "")]
    pub password: String,
}

#[derive(Clone, Debug, Section)]
pub struct AssistantLimits {
    /// The hosts that a project may connect a language model at. An empty list allows every host.
    #[env("DATENSTRECKE_LANGUAGE_MODEL_HOSTS", separator = ",")]
    pub hosts: Vec<String>,

    /// Answers that one process writes at the same time.
    #[env("DATENSTRECKE_ASSISTANT_ANSWERS", default = 32)]
    pub answers: usize,
}
