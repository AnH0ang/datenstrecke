use laravel::hash::Password;
use laravel::model::update;
use laravel::validation::{Field, RuleError, ValidationRule, invalid};

use crate::models::User;

/// What people choose most often, without the digits and signs that they put around it.
#[rustfmt::skip]
const COMMON: &[&str] = &[
    "abc", "abcd", "abcdef", "access", "admin", "administrator", "asdf", "asdfgh", "asdfghjkl", "baseball", "batman",
    "changeme", "charlie", "computer", "datenstrecke", "default", "dragon", "football", "freedom", "hello", "iloveyou",
    "internet", "letmein", "login", "master", "michael", "monkey", "mustang", "pass", "passw0rd", "password",
    "passwort", "princess", "qazwsx", "qwer", "qwert", "qwerty", "qwertyuiop", "qwertz", "qwertzuiop", "root",
    "secret", "shadow", "starwars", "summer", "sunshine", "superman", "test", "trustno", "welcome", "whatever",
    "winter", "zaqxsw", "zxcvbn", "zxcvbnm",
];

/// Gives somebody a new password. Every session that began with the old one ends.
pub async fn set_password(user: &mut User, password: &Password) -> laravel::Result<()> {
    if let Some(weakness) = weakness(password.as_str(), &user.name, user.address()) {
        invalid!(password => weakness);
    }

    update!(user { password }).await
}

/// Refuses a password that is guessed first. It goes on a field next to the ones with the name and the address.
pub struct Unguessable;

#[expect(
    clippy::unused_async_trait_impl,
    reason = "the trait is asynchronous for rules that ask a database"
)]
impl ValidationRule for Unguessable {
    async fn validate(&self, field: &Field<'_>) -> Result<(), RuleError> {
        let text = |name| field.get(name).and_then(|value| value.as_str()).unwrap_or_default();
        let password = field.value.and_then(|value| value.as_str()).unwrap_or_default();

        match weakness(password, text("name"), text("email")) {
            Some(weakness) => Err(field.reject(weakness)),
            None => Ok(()),
        }
    }
}

/// Why a password is weak: it is short, common, only digits, or the name or the address of its owner.
fn weakness(password: &str, name: &str, email: &str) -> Option<&'static str> {
    if password.chars().count() < 8 {
        return Some("The password needs 8 characters or more");
    }

    let written = password.to_lowercase();
    let core = written.trim_matches(|sign: char| !sign.is_alphabetic());

    if core.is_empty() || COMMON.contains(&core) {
        return Some("This password is too common");
    }

    let known = name
        .split_whitespace()
        .chain(email.split(['@', '.', '+', '-', '_']))
        .chain([name, email])
        .map(str::to_lowercase);

    for part in known.filter(|part| part.chars().count() > 3) {
        // Most of the password is something that everybody knows...
        if written.contains(&part) && part.len() * 10 >= written.len() * 7 {
            return Some("The password is too similar to the name or the address");
        }
    }

    None
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn what_is_guessed_first_is_weak() {
        let weak = |password| weakness(password, "Pat Doe", "patricia@example.com").is_some();

        for password in [
            "",
            "k3-Vq9",
            "password",
            "Password123!",
            "12345678",
            "patricia1",
            "patricia@example.com",
        ] {
            assert!(weak(password), "{password}");
        }

        for password in ["correct-horse-battery", "patricia likes long walks", "k3-Vq9-xT"] {
            assert!(!weak(password), "{password}");
        }
    }
}
