use std::sync::LazyLock;

use bytes::{BufMut, Bytes, BytesMut};
use serde_json::Value;
use tokio::sync::Semaphore;

use super::{Answer, Question, Situation, ask};
use crate::config::EngineConfig;
use crate::services::{blocking, runtime};
use crate::support::Problem;

/// Finds an answer while somebody waits: in the process that is there for it, or in this one.
pub async fn answer(situation: Situation, question: Question) -> laravel::Result<Answer> {
    let config = laravel::config().section::<EngineConfig>().clone();
    let work = async {
        match &config.runtime_url {
            Some(address) => ask_at(address, situation, question).await,
            None => here(situation, question).await,
        }
    };

    match tokio::time::timeout(config.patience.into(), work).await {
        Ok(answer) => answer,
        Err(_) => Err(Problem::new("timeout", "This took too long and was stopped").into()),
    }
}

/// So many questions are computed at the same time, and the others wait for their turn.
async fn here(situation: Situation, question: Question) -> laravel::Result<Answer> {
    static TURNS: LazyLock<Semaphore> =
        LazyLock::new(|| Semaphore::new(laravel::config().section::<EngineConfig>().tasks.max(1)));
    let _turn = TURNS.acquire().await?;

    blocking(move || ask(&situation, &question)).await
}

async fn ask_at(address: &str, situation: Situation, question: Question) -> laravel::Result<Answer> {
    unpacked(&runtime::send(address, "/runtime/questions", (situation, question)).await?)
}

/// The other end of [`answer`].
pub async fn serve(sent: &str) -> laravel::Result<Bytes> {
    let (situation, question) = runtime::receive(sent)?;

    packed(&here(situation, question).await?)
}

/// The length of the JSON, the JSON, and then the rows as they are.
fn packed(answer: &Answer) -> laravel::Result<Bytes> {
    let value = serde_json::to_vec(&answer.value)?;
    let mut content = BytesMut::with_capacity(9 + value.len() + answer.rows.as_ref().map_or(0, Vec::len));
    content.put_u64(value.len() as u64);
    content.put_slice(&value);

    if let Some(rows) = &answer.rows {
        content.put_u8(1);
        content.put_slice(rows);
    }

    Ok(content.freeze())
}

fn unpacked(content: &[u8]) -> laravel::Result<Answer> {
    let broken = || laravel::Error::msg("The answer of the runtime is broken");
    let (length, rest) = content.split_first_chunk::<8>().ok_or_else(broken)?;
    let length = usize::try_from(u64::from_be_bytes(*length))?;
    let (value, rows) = rest.split_at_checked(length).ok_or_else(broken)?;

    Ok(Answer {
        value: serde_json::from_slice::<Value>(value)?,
        rows: rows.split_first().map(|(_, rows)| rows.to_vec()),
    })
}

#[cfg(test)]
mod tests {
    use serde_json::json;

    use super::*;

    #[test]
    fn an_answer_comes_back_as_it_was_sent() {
        for rows in [None, Some(Vec::new()), Some(vec![1, 2, 3])] {
            let answer = Answer {
                value: json!({ "total": 3 }),
                rows: rows.clone(),
            };
            let found = unpacked(&packed(&answer).unwrap()).unwrap();

            assert_eq!((found.value, found.rows), (json!({ "total": 3 }), rows));
        }
    }
}
