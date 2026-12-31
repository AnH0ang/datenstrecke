/** What the Studio knows about a branch beside its text, for a model that describes the branch. */
import { stringify } from "yaml";

import type { Impact } from "@/entities/flow";

import type { Desk } from "./desk";
import { proofFacts } from "./proof";
import { checkFacts, cleanerAt } from "./runs";
import type { Try } from "./tries";

/** What a branch does to the columns of `prod`, or why nobody knows. */
export type Columns = { impact: Impact } | { problem: string };

/** The columns that go away or change, each with who still counts on it. */
function columnFacts(columns: Columns) {
  if ("problem" in columns) return `Not compared with prod: ${columns.problem}`;
  const { losses, unknown } = columns.impact;
  return {
    ...(losses.length
      ? {
          go_away_or_change: losses.map(({ dataset, column, before, after, whole, readers }) => ({
            what: whole
              ? `${dataset} goes away with all of its columns`
              : after
                ? `${dataset}.${column} changes from ${before} to ${after}`
                : `${dataset}.${column} goes away`,
            still_read_by: readers
              .filter((reader) => reader.now === "reads" || reader.now === "unknown")
              .map((reader) => reader.node),
          })),
        }
      : { result: "No column goes away or changes its type" }),
    ...(unknown.length && { not_known_for: unknown }),
  };
}

/** The newest try of a branch that has come to an end. */
export const lastTry = (tries: Record<string, Try>, project: string, env: string): Try | undefined =>
  Object.values(tries).findLast((tried) => tried.project === project && tried.env === env && tried.proof);

export async function changeFacts(
  desk: Pick<Desk, "project" | "branch" | "seesRows">,
  given: {
    head: string;
    columns: Columns;
    /** What the branch does to datasets that others count on, in words. */
    because: string[];
    tried: Try | undefined;
  },
): Promise<string> {
  const { head, columns, because, tried } = given;
  const clean = await cleanerAt(desk, tried?.commit ?? "");
  const facts = {
    columns_compared_with_prod: columnFacts(columns),
    ...(because.length && { needs_an_approval_because_of_certified_datasets: because }),
    last_try_on_the_branch: tried?.proof
      ? {
          ...(tried.commit !== head && { note: "The branch has newer commits, so this is about an older version" }),
          ...proofFacts(tried.proof, clean, (check) => checkFacts(check, clean)),
        }
      : "Nobody has tried it in this browser",
  };
  return stringify(facts, { lineWidth: 0 });
}
