export const TYPES = [
  "String",
  "Int64",
  "Int32",
  "Float64",
  "Float32",
  "Boolean",
  "Date",
  "Datetime(time_unit='us', time_zone=None)",
  "Categorical",
  "UInt32",
  "Int8",
  "Int16",
  "UInt64",
];

/** What the values of a setting do. */
export const VALUES: Record<string, Record<string, string>> = {
  balance: {
    weights: "Rows of rare classes count more",
    oversample: "Repeat rows of rare classes",
    smote: "Make up similar rows of rare classes (SMOTE)",
  },
  calibrate: { sigmoid: "With a curve (sigmoid)", isotonic: "Step by step (isotonic), from about 1,000 rows" },
  aggregate: { sum: "Their sum", mean: "Their mean", min: "The smallest", max: "The largest", last: "The last one" },
  missing: {
    linear: "A straight line between its neighbours",
    last: "The last value before it",
    zero: "Zero, because nothing happened",
    empty: "Nothing",
  },
  ensemble: { none: "Never", blend: "As their average (blend)", stack: "With a small model on top (stack)" },
};

/** What happens without a setting. A setting that is named here can be taken back in the form. */
export const UNSET: Record<string, string> = {
  balance: "Every row counts the same",
  calibrate: "Keep what the estimator says",
  ensemble: "As the preset does",
  every: "As far as most rows are apart",
  aggregate: "They are an error",
};
