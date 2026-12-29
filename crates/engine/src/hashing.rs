use blake2::Blake2bVar;
use blake2::digest::{Update, VariableOutput};

/// A short hash that is the same in every process and on every machine.
pub fn digest(text: &str, size: usize) -> String {
    let mut hash = Blake2bVar::new(size).expect("no hash here is longer than 64 bytes");
    let mut found = vec![0; size];
    hash.update(text.as_bytes());
    hash.finalize_variable(&mut found)
        .expect("the length is the one that was asked for");

    found.iter().fold(String::with_capacity(2 * size), |text, byte| {
        text + &format!("{byte:02x}")
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_hash_is_the_one_of_python() {
        // hashlib.blake2b(b"datenstrecke", digest_size=8).hexdigest()
        assert_eq!(digest("datenstrecke", 8), "7eb913a59a4a4233");
    }
}
