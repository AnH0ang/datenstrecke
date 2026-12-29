//! What a person needs to know about an error of a language model, without the answer of the server around it.

use laravel::Error;
use laravel::ai::{InsufficientCredits, Overloaded, ProviderError, RateLimited};
use laravel::http::client;

/// A server can answer an error with a whole page.
const LONGEST: usize = 500;

/// The words for an error. None of `secrets` is in them, also when a provider repeats what it got.
pub fn told(error: &Error, secrets: &[String]) -> String {
    let words = secrets.iter().fold(words(error), |words, secret| {
        words.replace(secret.as_str(), "[redacted]")
    });

    words
        .split_whitespace()
        .collect::<Vec<_>>()
        .join(" ")
        .chars()
        .take(LONGEST)
        .collect()
}

fn words(error: &Error) -> String {
    if let Some(error) = error.downcast_ref::<ProviderError>() {
        return match error.status {
            Some(status) => answered(status, &error.message),
            None => format!("The language model gave no answer: {}", error.message),
        };
    }
    if let Some(error) = error.downcast_ref::<RateLimited>() {
        return answered(429, &error.message);
    }
    if let Some(error) = error.downcast_ref::<Overloaded>() {
        return format!("The language model has too much to do. {}", error.message);
    }
    if let Some(error) = error.downcast_ref::<InsufficientCredits>() {
        return format!(
            "The account of the language model has no credit left. {}",
            error.message
        );
    }
    if let Some(error) = error.downcast_ref::<client::Error>() {
        return format!("The language model gave no answer: {error}");
    }

    error.to_string()
}

fn answered(status: u16, message: &str) -> String {
    let hint = match status {
        401 => ". The key is wrong",
        403 => ". The key may not do this",
        404 => ". No such model or address",
        _ => "",
    };

    format!("The language model answered {status}{hint}. {message}")
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_secret_is_never_repeated() {
        let error = ProviderError::new("openai", Some(401), "Incorrect key\n  sk-123", false);

        assert_eq!(
            told(&error.into(), &["sk-123".to_owned()]),
            "The language model answered 401. The key is wrong. Incorrect key [redacted]"
        );
    }

    #[test]
    fn a_whole_page_is_cut() {
        let error = ProviderError::new("openai", Some(502), "<p>".repeat(5_000), false);

        assert_eq!(told(&error.into(), &[]).chars().count(), LONGEST);
    }
}
