/** Checks that the assistant picks for a dataset. The engine suggests them from the rows, and the model only chooses. */
import { aspectsOf, checkKey, type Value } from "@/entities/flow";
import type { CheckProposal } from "@/shared/api";

/** A suggestion that the model chose, as the person reads it. */
export type CheckDraft = {
  /** What it checks, and what the rows say about it. Both are of the engine. */
  title: string;
  found: string;
  /** Why it matters, in the words of the model. */
  reason: string;
  check: Value;
  /** The model has set another bound than the engine, which the rows may not keep to. */
  changed: boolean;
};

const columnsOf = (value: unknown) => (Array.isArray(value) ? value.map(String).toSorted().join(", ") : "");

/** What a check is about, down to its columns. Bounds, a tolerance and the severity are no part of that. */
function subjectOf(check: Value): string[] {
  const inner = check[checkKey(check)];
  if (check.unique) return [`unique ${columnsOf(inner)}`];
  if (check.freshness) return [`freshness ${String((inner as Value).column)}`];
  // The number of rows is about no column.
  return aspectsOf(check).map((aspect) => aspect.replace(/ undefined$/, ""));
}

/** The check that a choice stands for, or in words why it cannot be taken. */
function checkOf(number: number, suggestion: CheckProposal, given: Value): Value | string {
  if (!Object.keys(given).length) return suggestion.check;
  const [wanted, about] = [subjectOf(given), subjectOf(suggestion.check)];
  if (checkKey(given) !== checkKey(suggestion.check) || !wanted.length || !wanted.every((item) => about.includes(item)))
    return `Suggestion ${number} is about "${about.join('", "')}". Only its bounds, tolerance and severity can change`;
  // The values come out of the rows, and never from a model.
  return given.accepted_values ? { ...given, accepted_values: suggestion.check.accepted_values } : given;
}

/** The choice of the model with what the engine knows about each. A number stands for the place in the list. */
export function checksDrafted(
  /** The place of one that the dataset has already is empty. */
  suggestions: (CheckProposal | undefined)[],
  chosen: { suggestion: number; reason: string; check: Value }[],
): { drafts: CheckDraft[]; problems: string[] } {
  const drafts: CheckDraft[] = [];
  const problems: string[] = [];
  for (const { suggestion: number, reason, check: given } of chosen) {
    const suggestion = suggestions[number - 1];
    if (!suggestion) {
      problems.push(`There is no suggestion ${number}`);
      continue;
    }
    const check = checkOf(number, suggestion, given);
    if (typeof check === "string") {
      problems.push(check);
      continue;
    }
    const key = checkKey(check);
    // Fewer columns, a tolerance or another severity still pass on the same rows.
    const changed =
      !check.not_null && !check.unique && JSON.stringify(check[key]) !== JSON.stringify(suggestion.check[key]);
    const title = Array.isArray(check.not_null) ? `No nulls in ${check.not_null.join(", ")}` : suggestion.title;
    drafts.push({ title, found: suggestion.reason, reason, check, changed });
  }
  return { drafts, problems };
}

/**
 * What a model gets to read about a suggestion. The texts of the engine quote what is in the rows, such as the smallest
 * value. So a model that may not see rows only reads what the check is about.
 */
export const suggestionFacts = (number: number, { title, reason, check }: CheckProposal, seesRows: boolean) =>
  seesRows ? { number, title, because: reason, check } : { number, about: subjectOf(check) };
