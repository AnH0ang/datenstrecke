/** Functions of Polars SQL that the expression editor completes. */
export const FUNCTIONS = [
  "ABS", "AVG", "CASE WHEN  THEN  ELSE  END", "CAST( AS )", "CEIL", "COALESCE", "CONCAT", "COUNT", "COUNT(DISTINCT )", "DATE_PART",
  "DATE_TRUNC", "DATEDIFF('day', , )", "ENDS_WITH", "EXP", "EXTRACT(YEAR FROM )", "FIRST", "FLOOR", "GREATEST", "IFNULL", "LAG",
  "LAST", "LEAST", "LEFT", "LENGTH", "LN", "LOWER", "MAX", "MEDIAN", "MIN", "NULLIF", "POWER", "QUANTILE_CONT", "RANK",
  "REGEXP_LIKE", "REPLACE", "RIGHT", "ROUND", "ROW_NUMBER", "SQRT", "STARTS_WITH", "STDDEV", "STRFTIME", "SUBSTR", "SUM", "TRIM",
  "TRY_CAST( AS )", "UPPER", "VARIANCE",
]; // prettier-ignore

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
  ensemble: { none: "Never", blend: "As their average (blend)", stack: "With a small model on top (stack)" },
};

/** What happens without a setting. A setting that is named here can be taken back in the form. */
export const UNSET: Record<string, string> = {
  balance: "Every row counts the same",
  calibrate: "Keep what the estimator says",
  ensemble: "As the preset does",
};
