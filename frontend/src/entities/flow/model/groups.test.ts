import { expect, test } from "vitest";

import { graphDerive } from "./graph";
import { collapsedMove, groupLabel, groupMove, groupPath, groupsAround } from "./groups";

const file = "flows/main.yaml";
/** One dataset for each entry: its name, and its group. */
const flow = (groups: Record<string, string>) => ({
  [file]: `datasets:\n${Object.entries(groups)
    .map(([name, group]) => `  ${name}: {connection: f, path: ${name}${group && `, group: ${group}`}}\n`)
    .join("")}`,
});
const around = (groups: Record<string, string>) => Object.fromEntries(groupsAround(graphDerive(flow(groups)).nodes));
const moved = (groups: Record<string, string>, from: string, to?: string) => {
  const files = flow(groups);
  const { nodes } = graphDerive(groupMove(files, graphDerive(files).nodes, from, to));
  return Object.fromEntries(nodes.map((node) => [node.name, node.value.group ?? ""]));
};

test("a path puts a group into another one", () => {
  expect(around({ a: "sales", b: "sales/cleaning", c: "sales/cleaning/raw", d: "" })).toEqual({
    a: ["sales"],
    b: ["sales", "sales/cleaning"],
    c: ["sales", "sales/cleaning", "sales/cleaning/raw"],
    d: [],
  });
});

test("a group that holds nothing but another one has no frame of its own", () => {
  // Such as a name from before there were groups in groups.
  expect(around({ a: "in/out", b: "in / out" })).toEqual({ a: ["in/out"], b: ["in/out"] });
  expect(around({ a: "in/out", b: "in/more" })).toEqual({ a: ["in", "in/out"], b: ["in", "in/more"] });
  expect(groupLabel("in/out", undefined)).toBe("in/out");
  expect(groupLabel("in/out", "in")).toBe("out");
  expect(groupLabel("inner", "in")).toBe("inner");
});

test("spaces and empty names in a path mean nothing", () => {
  expect(groupPath(" sales / cleaning/ ")).toBe("sales/cleaning");
  expect(groupPath("//")).toBe("");
  expect(groupPath(undefined)).toBe("");
});

test("a group is renamed, or moved into another one, with everything in it", () => {
  const groups = { a: "sales", b: "sales/raw", c: "sales2", d: "" };
  expect(moved(groups, "sales", "shop")).toEqual({ a: "shop", b: "shop/raw", c: "sales2", d: "" });
  expect(moved(groups, "sales", "all / sales")).toEqual({ a: "all/sales", b: "all/sales/raw", c: "sales2", d: "" });
  expect(moved(groups, "sales/raw", "sales2/raw")).toEqual({ a: "sales", b: "sales2/raw", c: "sales2", d: "" });
});

test("a group that is taken away leaves its members to the one around it", () => {
  const groups = { a: "sales/raw", b: "sales/raw/old", c: "sales" };
  expect(moved(groups, "sales/raw", "sales")).toEqual({ a: "sales", b: "sales/old", c: "sales" });
  expect(moved(groups, "sales")).toEqual({ a: "raw", b: "raw/old", c: "" });
});

test("what is collapsed stays so under its new path", () => {
  const collapsed = ["sales/raw", "sales/raw/old", "other"];
  expect(collapsedMove(collapsed, "sales", "shop")).toEqual(["shop/raw", "shop/raw/old", "other"]);
  expect(collapsedMove(collapsed, "sales/raw", "sales/new")).toEqual(["sales/new", "sales/new/old", "other"]);
  // Without its own frame, its members are seen in the one around it.
  expect(collapsedMove(collapsed, "sales/raw", "sales")).toEqual(["sales/old", "other"]);
  expect(collapsedMove(["sales", "sales/raw"], "sales")).toEqual(["raw"]);
});
