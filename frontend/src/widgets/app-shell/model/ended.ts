import { isActive } from "@/entities/run";
import type { RunOwnListOutputRuns as OwnRun } from "@/shared/api";

type Run = Pick<OwnRun, "id" | "status" | "finished_at">;

const endOf = (run: Run) => (run.finished_at ? Date.parse(run.finished_at) : 0);

/** The runs that ended between two answers. The first answer only says what had ended before the page was opened. */
export function runsEnded<T extends Run>(before: T[] | undefined, now: T[]): T[] {
  if (!before) return [];
  const going = new Set(before.filter((run) => isActive(run.status)).map((run) => run.id));
  const last = Math.max(0, ...before.map(endOf));
  // One that began and ended in between was never seen going on.
  return now.filter((run) => !isActive(run.status) && (going.has(run.id) || endOf(run) > last));
}

/**
 * When to look again: never while nothing goes on, soon for a run that has just begun, and at last twice a minute for
 * one that takes hours or waits for an approval.
 */
export function lookAgain(runs: Pick<OwnRun, "status" | "created_at">[], now: number): number | false {
  const going = runs.filter((run) => isActive(run.status)).map((run) => Date.parse(run.created_at));
  if (!going.length) return false;
  return Math.min(Math.max((now - Math.max(...going)) / 20, 3_000), 30_000);
}

const KEY = "runs:told";

/** Whether another tab has already told it. From now on, it has been told. */
export function runTold(id: string): boolean {
  const told = (localStorage.getItem(KEY) ?? "").split(",");
  if (told.includes(id)) return true;
  localStorage.setItem(KEY, [id, ...told].slice(0, 50).join(","));
  return false;
}
