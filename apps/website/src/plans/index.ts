import binRecency from "./bin_recency.txt?raw";
import evaluateChurn from "./evaluate_churn.txt?raw";
import joinFeatures from "./join_features.txt?raw";
import rateByPlan from "./rate_by_plan.txt?raw";
import scoreCustomers from "./score_customers.txt?raw";
import splitCustomers from "./split_customers.txt?raw";
import summarizeActivity from "./summarize_activity.txt?raw";
import trainChurn from "./train_churn.txt?raw";
import trainChurnOnRequest from "./train_churn_on_request.txt?raw";

export type Action = "build" | "reuse" | "keep";
export type Row = { step: string; action: Action; reason: string };
/** A line of the diff: added, removed or unchanged. */
export type Line = ["+" | "-" | " ", string];
export type Edit = { file: string; diff: Line[]; plan: Row[]; onRequest?: Row[] };

const LINE = /^ +(build|reuse|keep) +(\S+) +[0-9a-f]{12} {2}(.*)$/gm;

/** Reads what `datenstrecke plan` prints. Its lines about files that are read in place are left out. */
const read = (printed: string): Row[] =>
  [...printed.matchAll(LINE)].map(([, action, step = "", reason = ""]) => ({ step, action: action as Action, reason }));

const FEATURES = "flows/features.yaml";
const MODEL = "flows/model.yaml";

/** An edit of each step of examples/churn, and the plan that the engine then made. README.md says how to record them. */
export const EDITS = {
  summarize_activity: {
    file: FEATURES,
    diff: [
      [" ", "n_purchases: COUNT(*) FILTER (WHERE kind = 'purchase')"],
      ["-", "spend: SUM(amount)"],
      ["+", "spend: SUM(amount) FILTER (WHERE amount > 0)"],
    ],
    plan: read(summarizeActivity),
  },
  join_features: {
    file: FEATURES,
    diff: [
      ["+", "- filter: country = 'DE'"],
      [" ", "- join: {with: activity, on: [customer_id], how: left}"],
    ],
    plan: read(joinFeatures),
  },
  rate_by_plan: {
    file: FEATURES,
    diff: [
      [" ", "GROUP BY plan"],
      ["-", "ORDER BY churn_rate DESC"],
      ["+", "ORDER BY customers DESC"],
    ],
    plan: read(rateByPlan),
  },
  bin_recency: {
    file: FEATURES,
    diff: [
      [" ", "function: steps.features:bin_recency"],
      ["-", "params: {edges: [7, 30, 90]}"],
      ["+", "params: {edges: [7, 14, 30, 90]}"],
    ],
    plan: read(binRecency),
  },
  split_customers: {
    file: MODEL,
    diff: [
      ["-", "into: {train: 0.8, test: 0.2}"],
      ["+", "into: {train: 0.7, test: 0.3}"],
      [" ", "by: [customer_id]"],
    ],
    plan: read(splitCustomers),
  },
  train_churn: {
    file: MODEL,
    diff: [
      [" ", "estimator: lightgbm.LGBMClassifier"],
      ["-", "params: {n_estimators: 200, learning_rate: 0.05}"],
      ["+", "params: {n_estimators: 200, learning_rate: 0.1}"],
    ],
    plan: read(trainChurn),
    onRequest: read(trainChurnOnRequest),
  },
  evaluate_churn: {
    file: MODEL,
    diff: [
      [" ", "checks:"],
      ["-", "  - metric: {name: roc_auc, min: 0.75}"],
      ["+", "  - metric: {name: roc_auc, min: 0.8}"],
    ],
    plan: read(evaluateChurn),
  },
  score_customers: {
    file: MODEL,
    diff: [
      [" ", "connection: warehouse"],
      ["-", "path: ml/churn_scores.parquet"],
      ["+", "path: ml/scores.parquet"],
    ],
    plan: read(scoreCustomers),
  },
} satisfies Record<string, Edit>;

export type Step = keyof typeof EDITS;
