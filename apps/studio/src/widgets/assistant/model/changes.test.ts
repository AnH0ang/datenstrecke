import { readFileSync } from "node:fs";
import { expect, test } from "vitest";

import { type Files, nodesDelete, nodeSet, nodesSet } from "@/entities/flow";

import { changesOf } from "./changes";

const files: Files = Object.fromEntries(
  ["datenstrecke.yaml", "flows/features.yaml", "flows/model.yaml"].map((path) => [
    path,
    readFileSync(`../../examples/churn/${path}`, "utf8"),
  ]),
);

test("an added node, a changed one and a deleted one", () => {
  const added = nodesSet(
    files,
    "flows/features.yaml",
    "transforms: {newest: {type: limit, inputs: {data: events}, outputs: {data: few}, limit: 5}}",
  ).files;
  const changed = nodeSet(added, "customers", ["description"], "All of them");
  const after = nodesDelete(changed, ["evaluate_churn"]);
  expect(changesOf(files, after)).toEqual([
    { name: "newest", kind: "added", about: "limit" },
    { name: "customers", kind: "changed", about: "table" },
    { name: "few", kind: "added", about: "table" },
    { name: "evaluate_churn", kind: "removed", about: "evaluate" },
    { name: "evaluation", kind: "removed", about: "evaluation" },
  ]);
});

test("a comment changes no node", () => {
  const commented = { ...files, "flows/model.yaml": `# hello\n${files["flows/model.yaml"]}` };
  expect(changesOf(files, commented)).toEqual([]);
});
