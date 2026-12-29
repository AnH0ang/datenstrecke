//! A language model that says what a test wants, in the Chat Completions API of `OpenAI`.

use app::models::{LanguageModel, LanguageModelConfig, LanguageModelKind, LanguageModelSecrets, Project};
use laravel::model::create;
use serde_json::{Value, json};

pub const ADDRESS: &str = "https://models.example.com/v1";
pub const KEY: &str = "sk-very-secret";

/// The model `gpt` of a project.
pub async fn connected(project: &Project, sees_rows: bool) -> laravel::Result<LanguageModel> {
    let config = LanguageModelConfig {
        model: "gpt-large".to_owned(),
        base_url: ADDRESS.to_owned(),
    };
    let secrets = LanguageModelSecrets {
        api_key: KEY.to_owned(),
        ..LanguageModelSecrets::default()
    };

    create!(LanguageModel {
        project_id: project.id,
        name: "gpt",
        kind: LanguageModelKind::Openai,
        config,
        secrets,
        sees_rows,
    })
    .await
}

/// A model that says something.
pub fn says(text: &str) -> String {
    stream(&[json!({ "content": text })], "stop")
}

/// A model that wants to use a tool.
pub fn calls(id: &str, tool: &str, arguments: &Value) -> String {
    let function = json!({ "name": tool, "arguments": arguments.to_string() });
    let call = json!({ "index": 0, "id": id, "type": "function", "function": function });

    stream(&[json!({ "tool_calls": [call] })], "tool_calls")
}

fn stream(deltas: &[Value], reason: &str) -> String {
    let chunk = |delta: &Value, reason: Option<&str>| {
        let choice = json!({ "index": 0, "delta": delta, "finish_reason": reason });
        format!(
            "data: {}\n\n",
            json!({ "id": "x", "model": "gpt-large", "choices": [choice] })
        )
    };
    let mut text: String = deltas.iter().map(|delta| chunk(delta, None)).collect();
    text.push_str(&chunk(&json!({}), Some(reason)));
    text.push_str("data: [DONE]\n\n");

    text
}

/// A server on this computer in the place of a language model. It sends `answer` to every request, and leaves the
/// connection open until the other side closes it.
pub struct Local {
    pub address: String,
    /// How many requests came in, and how many of their connections were closed by the other side.
    pub seen: tokio::sync::watch::Receiver<(usize, usize)>,
}

impl Local {
    pub async fn sends(answer: impl Fn(&str) -> String) -> Self {
        use tokio::io::{AsyncReadExt, AsyncWriteExt};

        let listener = tokio::net::TcpListener::bind("127.0.0.1:0").await.unwrap();
        let port = listener.local_addr().unwrap().port();
        let answer = answer(&port.to_string());
        let (sender, seen) = tokio::sync::watch::channel((0, 0));

        tokio::spawn(async move {
            while let Ok((mut connection, _)) = listener.accept().await {
                let (answer, sender) = (answer.clone(), sender.clone());
                tokio::spawn(async move {
                    let mut read = vec![0; 1 << 20];
                    let mut request = String::new();

                    while !request.contains("\r\n\r\n") {
                        let length = connection.read(&mut read).await.unwrap();
                        request.push_str(&String::from_utf8_lossy(&read[..length]));
                    }

                    sender.send_modify(|seen| seen.0 += 1);
                    connection.write_all(answer.as_bytes()).await.unwrap();

                    while connection.read(&mut read).await.is_ok_and(|length| length > 0) {}

                    sender.send_modify(|seen| seen.1 += 1);
                });
            }
        });

        Self {
            address: format!("http://127.0.0.1:{port}/v1"),
            seen,
        }
    }
}
