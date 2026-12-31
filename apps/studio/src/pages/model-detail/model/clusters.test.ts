import { expect, test } from "vitest";

import type { Trait } from "@/shared/api";

import {
  apartTell,
  middlesOf,
  namesNow,
  namesOf,
  namesProblem,
  silhouetteShape,
  strengthOf,
  traitsOf,
  triedOf,
} from "./clusters";

const trait = (feature: string, apart: number[], more: Partial<Trait> = {}): Trait => ({
  feature,
  value: "",
  kind: "number",
  inside: [52.13, 16],
  outside: [16.9, 40],
  apart,
  ...more,
});

test("what sets a cluster apart the most comes first, whatever its direction", () => {
  const traits = [trait("minutes", [1.2, -0.1]), trait("hour", [-2, 0.4]), trait("age", [0.1, 3])];
  expect(traitsOf(traits, 0).map((item) => item.feature)).toEqual(["hour", "minutes"]);
  expect(traitsOf(traits, 1, 1).map((item) => item.feature)).toEqual(["age"]);
  expect([strengthOf(-1), strengthOf(5)]).toEqual([0.5, 1]);
});

test("a cell of the profile says in words how a cluster lies to the others", () => {
  expect(apartTell(trait("minutes", [2.31, 0]), 0, "Long ride")).toBe(
    "minutes: 52.1 in Long ride, 16.9 in the others. 2.31 standard deviations more",
  );
  const plan = trait("plan", [0, -1], { kind: "share", value: "pro", inside: [0.9, 0.12], outside: [0.12, 0.9] });
  expect(apartTell(plan, 1, "Savers")).toBe(
    "plan is pro: 12% in Savers, 90% in the others. 1 standard deviations less",
  );
  const day = trait("arrives", [0, 1], { kind: "date", inside: [20_635.4, null], outside: [null, 0] });
  expect(apartTell(day, 0, "Early")).toBe(
    "arrives: 2026-07-01 in Early, empty in the others. 0 standard deviations more",
  );
});

test("the numbers that were tried are in their order", () => {
  const trial = (number: number, value: number) => ({ candidate: "kmeans", params: { n_clusters: number }, value });
  expect(triedOf([trial(4, 0.5), trial(3, 0.4)])).toEqual([
    { clusters: 3, silhouette: 0.4 },
    { clusters: 4, silhouette: 0.5 },
  ]);
});

test("the number of a cluster stands in the middle of its rows", () => {
  const points = [
    [0, 0, 0],
    [2, 4, 0],
    [9, 9, 2],
  ];
  expect(middlesOf(points, 3)).toEqual([
    { x: 1, y: 2, place: 0 },
    { x: 9, y: 9, place: 2 },
  ]);
});

test("only names that say something new go into the flow", () => {
  expect(namesOf([" Savers ", "", "Cluster 3", "Spenders"])).toEqual({ "1": "Savers", "4": "Spenders" });
  expect(namesOf(["", "Cluster 2"])).toBeUndefined();
  expect(namesProblem(["Savers", "", "Cluster 2"])).toBe("Two clusters are called Cluster 2");
  expect(namesProblem(["Savers", "", ""])).toBeUndefined();
});

test("the form for names starts with what the flow says, or else with the version", () => {
  const clusters = [{ name: "Savers" }, { name: "Cluster 2" }];
  expect(namesNow(clusters, undefined)).toEqual(["Savers", ""]);
  expect(namesNow(clusters, { "2": "Spenders" })).toEqual(["", "Spenders"]);
});

test("a silhouette goes from the best row at the top to the worst one, and back on zero", () => {
  expect(silhouetteShape([1, -0.5], -1, 1)).toBe("50.00,0 100.00,0.00 100.00,50.00 25.00,50.00 25.00,100.00 50.00,100");
});
