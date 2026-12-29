use rand::rngs::StdRng;
use rand::{RngExt, SeedableRng};
use rand_distr::{Distribution, Gamma, Poisson, StandardNormal};

/// Random numbers that are the same in every run.
pub struct Chance(StdRng);

impl Chance {
    pub fn new(seed: u64) -> Self {
        Self(StdRng::seed_from_u64(seed))
    }

    /// From 0 to 1.
    pub fn next(&mut self) -> f64 {
        self.0.random()
    }

    /// A whole number from `least` on, below `limit`.
    pub fn between(&mut self, least: i64, limit: i64) -> i64 {
        self.0.random_range(least..limit)
    }

    /// Around 0, with this standard deviation.
    pub fn normal(&mut self, deviation: f64) -> f64 {
        let drawn: f64 = self.0.sample(StandardNormal);

        drawn * deviation
    }

    /// Never negative, and `shape * scale` on average.
    pub fn gamma(&mut self, shape: f64, scale: f64) -> f64 {
        Gamma::new(shape, scale).map_or(0.0, |gamma| gamma.sample(&mut self.0))
    }

    /// How often something happens that happens `mean` times on average.
    pub fn count(&mut self, mean: f64) -> usize {
        Poisson::new(mean).map_or(0, |poisson| poisson.sample(&mut self.0) as usize)
    }

    /// One of several things, each with its weight.
    pub fn pick<T: Copy>(&mut self, options: &[(T, f64)]) -> T {
        let total: f64 = options.iter().map(|(_, weight)| weight).sum();
        let mut left = self.next() * total;

        for (option, weight) in options {
            if left < *weight {
                return *option;
            }

            left -= weight;
        }

        options[options.len() - 1].0
    }

    /// One of several things, each as likely as the others.
    pub fn any<T: Copy>(&mut self, options: &[T]) -> T {
        options[self.0.random_range(0..options.len())]
    }
}
