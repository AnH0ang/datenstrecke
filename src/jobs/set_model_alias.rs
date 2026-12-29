use laravel::queue::{Queueable, job};

use crate::services::mlflow;

/// Lets the alias of an environment in MLflow follow the pointer to a model.
#[derive(Queueable)]
pub struct SetModelAlias {
    pub project: String,
    pub model: String,
    pub environment: String,
    pub version: String,
}

#[job(name = "models.alias", tries = 5, backoff = [10.seconds(), 1.minutes(), 10.minutes()], timeout = 30.seconds())]
impl SetModelAlias {
    async fn handle(self) -> laravel::Result<()> {
        mlflow::set_alias(&self.project, &self.model, &self.environment, &self.version).await
    }
}
