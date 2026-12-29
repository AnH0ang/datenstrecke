use laravel::ai;

use crate::ai::schema;

/// The fields of transforms, ops, checks and datasets, as JSON Schema.
#[ai::tool]
pub async fn schema_get(
    /// Names from the list in your instructions, such as QueryTransform, JoinOp and UniqueCheck
    parts: Vec<String>,
) -> laravel::Result<String> {
    Ok(schema::parts(&parts)?)
}
