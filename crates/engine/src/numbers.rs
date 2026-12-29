//! Numbers as people read them.

/// `1234567` as `1,234,567`.
pub fn grouped(number: i64) -> String {
    let digits = number.unsigned_abs().to_string();
    let mut written = String::with_capacity(digits.len() * 4 / 3 + 1);

    if number < 0 {
        written.push('-');
    }

    for (place, digit) in digits.char_indices() {
        if place > 0 && (digits.len() - place).is_multiple_of(3) {
            written.push(',');
        }

        written.push(digit);
    }

    written
}

/// A number with so many digits that count, as `%g` of C writes it: `0.1235`, `1200` or `1.2e+07`.
pub fn general(number: f64, digits: usize) -> String {
    if number == 0.0 || !number.is_finite() {
        return if number == 0.0 {
            "0".to_owned()
        } else {
            number.to_string()
        };
    }

    let rounded = format!("{number:.*e}", digits - 1);
    let (mantissa, power) = rounded.split_once('e').expect("an exponent was asked for");
    let power: i32 = power.parse().expect("the exponent is a number");
    let trimmed = |text: &str| {
        if text.contains('.') {
            text.trim_end_matches('0').trim_end_matches('.').to_owned()
        } else {
            text.to_owned()
        }
    };

    if power < -4 || power >= i32::try_from(digits).unwrap_or(i32::MAX) {
        let sign = if power < 0 { '-' } else { '+' };

        return format!("{}e{sign}{:02}", trimmed(mantissa), power.abs());
    }

    let places = usize::try_from(i32::try_from(digits).unwrap_or(i32::MAX) - 1 - power).unwrap_or_default();

    trimmed(&format!("{number:.places$}"))
}

/// `3 rows` or `1 row`.
pub fn counted(count: i64, one: &str, many: &str) -> String {
    format!("{} {}", grouped(count), if count == 1 { one } else { many })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn thousands_are_grouped() {
        assert_eq!(
            [0, 999, 1000, -1_234_567].map(grouped),
            ["0", "999", "1,000", "-1,234,567"]
        );
        assert_eq!(counted(1, "row", "rows"), "1 row");
    }

    #[test]
    fn a_number_is_as_short_as_its_digits_allow() {
        let found = [0.0, 0.123_456, 1200.0, 12_345.678, 1e-5, 8.0, 99_999.5].map(|number| general(number, 4));

        assert_eq!(found, ["0", "0.1235", "1200", "1.235e+04", "1e-05", "8", "1e+05"]);
    }
}
