//! The names of the usual metrics. They are computed in Python.

use indexmap::IndexMap;

/// In the order in which people read them.
const METRICS: [&str; 17] = [
    "roc_auc",
    "average_precision",
    "f1",
    "precision",
    "recall",
    "accuracy",
    "balanced_accuracy",
    "mcc",
    "profit",
    "log_loss",
    "brier",
    "rmse",
    "mae",
    "mape",
    "r2",
    "interval_coverage",
    "interval_width",
];

/// Whether less of a usual metric is better.
pub fn is_minimized(name: &str) -> bool {
    matches!(name, "log_loss" | "brier" | "rmse" | "mae" | "mape" | "interval_width")
}

/// The main metric first, then the usual ones, and then the others by their names.
pub fn sorted(metrics: &IndexMap<String, f64>, main: &str) -> IndexMap<String, f64> {
    let place = |name: &str| METRICS.iter().position(|usual| *usual == name).unwrap_or(METRICS.len());
    let mut found = metrics.clone();
    found.sort_by(|one, _, other, _| (one != main, place(one), one).cmp(&(other != main, place(other), other)));

    found
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::learning::OPTIONS;

    #[test]
    fn metrics_come_in_the_order_in_which_people_read_them() {
        let metrics = ["zeal", "accuracy", "roc_auc", "alike", "f1"].map(|name| (name.to_owned(), 0.5));
        let found = sorted(&IndexMap::from(metrics), "accuracy");

        assert_eq!(
            found.keys().collect::<Vec<_>>(),
            ["accuracy", "roc_auc", "f1", "alike", "zeal"]
        );
    }

    #[test]
    fn a_version_can_be_chosen_by_the_ones_that_training_measures() {
        let later = ["profit", "interval_coverage", "interval_width"];
        let found: Vec<_> = METRICS.into_iter().filter(|name| !later.contains(name)).collect();

        assert_eq!(OPTIONS.metrics, found);
    }
}
