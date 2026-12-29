//! The random numbers of Python. A sample that was drawn there stays the same here, and with it every fingerprint.

use rand_mt::Mt;

pub struct Random(Mt);

impl Random {
    /// As `random.Random(seed)`, which takes the number without its sign and in pieces of 32 bits.
    pub fn new(seed: i64) -> Self {
        let seed = seed.unsigned_abs();
        let (low, high) = ((seed & 0xffff_ffff) as u32, (seed >> 32) as u32);

        Self(if high == 0 {
            Mt::new_with_key([low])
        } else {
            Mt::new_with_key([low, high])
        })
    }

    /// As `random()`: a number from 0 to 1 with 53 random bits.
    pub fn next(&mut self) -> f64 {
        let (high, low) = (self.0.next_u32() >> 5, self.0.next_u32() >> 6);

        (f64::from(high) * 67_108_864.0 + f64::from(low)) / 9_007_199_254_740_992.0
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_numbers_are_those_of_python() {
        // python -c "import random; r = random.Random(0); print(r.random(), r.random()); print(random.Random(42).random())"
        let mut random = Random::new(0);

        assert_eq!(
            [random.next(), random.next()],
            [0.844_421_851_525_048_1, 0.757_954_402_940_302_5]
        );
        assert_eq!(Random::new(42).next(), 0.639_426_798_457_883_7);
    }
}
