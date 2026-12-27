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

export const ESTIMATORS: { value: string; label: string; hint: string; params: string[] }[] = [
  {
    value: "lightgbm.LGBMClassifier",
    label: "LightGBM classifier",
    hint: "Gradient boosting",
    params: [
      "n_estimators",
      "learning_rate",
      "num_leaves",
      "max_depth",
      "min_child_samples",
      "subsample",
      "colsample_bytree",
    ],
  },
  {
    value: "lightgbm.LGBMRegressor",
    label: "LightGBM regressor",
    hint: "Gradient boosting",
    params: ["n_estimators", "learning_rate", "num_leaves", "max_depth", "min_child_samples"],
  },
  {
    value: "sklearn.linear_model.LogisticRegression",
    label: "Logistic regression",
    hint: "Linear classifier",
    params: ["C", "max_iter", "class_weight"],
  },
  { value: "sklearn.linear_model.Ridge", label: "Ridge regression", hint: "Linear regressor", params: ["alpha"] },
  { value: "sklearn.linear_model.LinearRegression", label: "Linear regression", hint: "Linear regressor", params: [] },
  {
    value: "sklearn.ensemble.RandomForestClassifier",
    label: "Random forest classifier",
    hint: "Bagged trees",
    params: ["n_estimators", "max_depth", "min_samples_leaf", "max_features"],
  },
  {
    value: "sklearn.ensemble.RandomForestRegressor",
    label: "Random forest regressor",
    hint: "Bagged trees",
    params: ["n_estimators", "max_depth", "min_samples_leaf"],
  },
  {
    value: "sklearn.tree.DecisionTreeClassifier",
    label: "Decision tree classifier",
    hint: "One tree",
    params: ["max_depth", "min_samples_leaf"],
  },
  {
    value: "sklearn.dummy.DummyClassifier",
    label: "Baseline classifier",
    hint: "Ignores the features",
    params: ["strategy"],
  },
  {
    value: "sklearn.dummy.DummyRegressor",
    label: "Baseline regressor",
    hint: "Ignores the features",
    params: ["strategy"],
  },
];

export const METRICS = [
  "roc_auc",
  "average_precision",
  "f1",
  "precision",
  "recall",
  "accuracy",
  "profit",
  "log_loss",
  "rmse",
  "mae",
  "r2",
];
