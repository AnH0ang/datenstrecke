import { expect, test } from "vitest";

import { lookAgain, runsEnded } from "./ended";

type Status = "running" | "succeeded" | "failed";
const run = (id: string, status: Status, minute?: number) => ({
  id,
  status,
  finished_at: minute === undefined ? null : `2026-12-29T10:${String(minute).padStart(2, "0")}:00Z`,
});
const ended = (before: ReturnType<typeof run>[] | undefined, now: ReturnType<typeof run>[]) =>
  runsEnded(before, now).map(({ id }) => id);

test("a run is told once, when it has ended", () => {
  const [going, over] = [[run("a", "running")], [run("a", "failed", 5)]];
  expect(ended(going, going)).toEqual([]);
  expect(ended(going, over)).toEqual(["a"]);
  expect(ended(over, over)).toEqual([]);
});

test("what had ended before the page was opened is not told", () => {
  expect(ended(undefined, [run("a", "succeeded", 5)])).toEqual([]);
  // An older run moves up when a newer one is gone, for example with its project.
  expect(ended([run("b", "succeeded", 5)], [run("a", "succeeded", 1)])).toEqual([]);
});

test("a run that began and ended between two answers is told", () => {
  expect(ended([], [run("a", "succeeded", 5)])).toEqual(["a"]);
  expect(ended([run("a", "succeeded", 5)], [run("b", "failed", 6), run("a", "succeeded", 5)])).toEqual(["b"]);
});

test("two runs that end in another order than they are seen are both told", () => {
  const first = [run("a", "running"), run("b", "running")];
  const second = [run("a", "running"), run("b", "succeeded", 6)];
  expect(ended(first, second)).toEqual(["b"]);
  expect(ended(second, [run("b", "succeeded", 6), run("a", "succeeded", 5)])).toEqual(["a"]);
});

test("the server is asked only while a run is going on, and less often the longer it takes", () => {
  const now = Date.parse("2026-12-29T12:00:00Z");
  const begun = (time: string, status: Status = "running") => ({ status, created_at: `2026-12-29T${time}Z` });
  expect(lookAgain([], now)).toBe(false);
  expect(lookAgain([begun("11:59:59", "succeeded")], now)).toBe(false);
  expect(lookAgain([begun("11:59:59")], now)).toBe(3_000);
  expect(lookAgain([begun("11:55:00")], now)).toBe(15_000);
  expect(lookAgain([begun("02:00:00")], now)).toBe(30_000);
  // The youngest one says how soon.
  expect(lookAgain([begun("02:00:00"), begun("11:59:30")], now)).toBe(3_000);
});
