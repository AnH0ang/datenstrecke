use laravel::model::update;

use crate::ai::{Provider, Trial};
use crate::models::LanguageModel;

/// Asks a model to use a tool, as the assistant does, and remembers how it went. Gives what is wrong, or nothing.
pub async fn test(mut model: LanguageModel) -> laravel::Result<String> {
    let error = Trial.run(&Provider::of(&model)?).await;
    update!(model {
        tested_at: laravel::now(),
        test_error: &error
    })
    .await?;
    tracing::info!(model = model.name, ok = error.is_empty(), "language model tested");

    Ok(error)
}
