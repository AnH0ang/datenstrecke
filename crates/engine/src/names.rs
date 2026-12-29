//! How a message helps with a name that does not exist.

/// The end of a message about an unknown name: the closest known one, or else `otherwise`.
pub fn suggest<T: AsRef<str>>(name: &str, known: &[T], otherwise: &str) -> String {
    let closest = known
        .iter()
        .map(|known| {
            (
                strsim::normalized_damerau_levenshtein(name, known.as_ref()),
                known.as_ref(),
            )
        })
        .filter(|(likeness, _)| *likeness >= 0.6)
        .max_by(|one, other| one.0.total_cmp(&other.0));

    closest.map_or_else(|| otherwise.to_owned(), |(_, known)| format!(". Did you mean {known}?"))
}

pub fn listed<T: AsRef<str>>(names: &[T]) -> String {
    names.iter().map(AsRef::as_ref).collect::<Vec<_>>().join(", ")
}

pub fn column_missing<T: AsRef<str>>(name: &str, columns: &[T]) -> String {
    format!(
        "Column {name} not found{}",
        suggest(name, columns, &format!(". Valid columns: {}", listed(columns)))
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_typing_error_gets_the_closest_name() {
        let known = ["amount", "customer", "country"];

        assert_eq!(suggest("amuont", &known, ""), ". Did you mean amount?");
        assert_eq!(suggest("zebra", &known, ". Nothing fits"), ". Nothing fits");
        assert_eq!(
            column_missing("x", &known),
            "Column x not found. Valid columns: amount, customer, country"
        );
    }
}
