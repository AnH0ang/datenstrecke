/** The checks that the editor offers, and the suggested ones that are still missing. */
import { checkKey, type Value } from "@/entities/flow";
import type { CheckProposal } from "@/shared/api";

type CheckType = {
  title: string;
  hint: string;
  /** What a new one starts with. */
  start: Value;
  /** For a model and an evaluation, which are checked by their metrics. */
  models?: boolean;
};

export const CHECKS: Record<string, CheckType> = {
  not_null: { title: "No nulls", hint: "Listed columns have a value in every row", start: { not_null: [] } },
  unique: { title: "Unique key", hint: "Listed columns identify each row", start: { unique: [] } },
  expr: { title: "Rule", hint: "An expression is true for every row", start: { expr: "" } },
  share: {
    title: "Expected share",
    hint: "An expression is true for a share of the rows of a segment",
    start: { share: { where: "", expr: "", min: 0.9 } },
  },
  accepted_values: {
    title: "Accepted values",
    hint: "A column holds only listed values",
    start: { accepted_values: {} },
  },
  exists_in: {
    title: "Exists in another dataset",
    hint: "Every value of a column is there in another dataset as well",
    start: { exists_in: { dataset: "", columns: { "": "" } } },
  },
  statistic: {
    title: "Statistic",
    hint: "The mean, the sum or another statistic of a column is within bounds",
    start: { statistic: { column: "", name: "min", min: 0 } },
  },
  row_count: { title: "Row count", hint: "The number of rows is within bounds", start: { row_count: { min: 1 } } },
  usual: {
    title: "As usual",
    hint: "The row count or a statistic is about the same as in the last builds",
    start: { usual: { name: "rows" }, severity: "warn" },
  },
  freshness: {
    title: "Freshness",
    hint: "The newest value is recent enough",
    start: { freshness: { column: "", max_age: "2d" } },
  },
  schema: { title: "Schema contract", hint: "Columns and types match a pinned contract", start: { schema: {} } },
  metric: {
    title: "Metric",
    hint: "A model metric meets a bound",
    start: { metric: { name: "roc_auc", min: 0.7 } },
    models: true,
  },
  drift: {
    title: "Drift",
    hint: "A distribution stays close to a reference",
    start: { drift: { against: "previous", max_psi: 0.2 } },
  },
  approval: { title: "Approval", hint: "A person approves the snapshot", start: { approval: "prod" } },
};

/** The checks that can let some rows break their rule. */
export const TOLERANT = new Set(["not_null", "unique", "accepted_values", "exists_in"]);

const names = (value: unknown): string[] => (Array.isArray(value) ? value.map(String) : Object.keys(value ?? {}));

/** What a check looks at. Two that look at the same are not both needed. */
function aspects(check: Value): string[] {
  const key = checkKey(check);
  const inner = check[key] as Record<string, unknown>;
  switch (key) {
    case "not_null":
    case "accepted_values":
      return names(check[key]).map((column) => `${key} ${column}`);
    case "statistic":
    case "usual":
      return [`${key} ${String(inner.name)} ${String(inner.column)}`];
    default:
      return [key];
  }
}

/** The suggestions that no check covers yet. One for several columns keeps the ones that are left. */
export function proposalsLeft(proposals: CheckProposal[], checks: Value[]): CheckProposal[] {
  const covered = new Set(checks.flatMap(aspects));
  return proposals.flatMap((proposal) => {
    const left = aspects(proposal.check).filter((aspect) => !covered.has(aspect));
    if (!left.length) return [];
    if (left.length === aspects(proposal.check).length || checkKey(proposal.check) !== "not_null") return [proposal];
    const columns = names(proposal.check.not_null).filter((column) => left.includes(`not_null ${column}`));
    return [{ ...proposal, title: `No nulls in ${columns.join(", ")}`, check: { not_null: columns } }];
  });
}
