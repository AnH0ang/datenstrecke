import { expect, test } from "vitest";

import { graphDerive } from "@/entities/flow";

import { cardsBuild } from "./cards";
import { type Fold, foldsRead } from "./folds";

const graph = graphDerive({
  "flows/one.yaml": `
datasets:
  a: {connection: f, path: a, group: raw}
  times: {values: {types: {x: Int64}, rows: [[1], [2]]}}
transforms:
  ab: {type: sync, inputs: {data: a}, outputs: {data: b}, group: raw, enabled: false}
notes:
  first: {text: About a, near: a}
  second: {text: About nothing}
  third: {text: About another flow, near: bc}
`,
  "flows/two.yaml": "transforms:\n  bc: {type: sync, inputs: {data: b}, outputs: {data: c}}\n",
});

type Options = { collapsed?: string[]; folds?: Fold[]; lit?: string[]; selected?: string[] };
const built = (flow: string, options: Options = {}) =>
  cardsBuild({
    graph,
    flow,
    check: undefined,
    states: {},
    run: undefined,
    color: "status",
    found: options.lit && { lit: new Set(options.lit), hits: [], elsewhere: 0 },
    selected: options.selected ?? [],
    collapsed: options.collapsed ?? [],
    folded: foldsRead(graph, options.folds ?? [], flow),
    changes: {},
  });
const ids = (cards: { id: string }[]) => cards.map((card) => card.id).toSorted();

test("a disabled transform and a typed table say what they are", () => {
  const cards = new Map(built("flows/one.yaml").cards.map((card) => [card.id, card]));
  expect(cards.get("ab")).toMatchObject({ disabled: true, state: "Disabled" });
  expect(cards.get("times")).toMatchObject({ state: "Typed in", detail: "table · 2 rows" });
});

test("a collapsed group is one card, and is disabled when all of its transforms are", () => {
  const { cards, notes } = built("flows/one.yaml", { collapsed: ["raw"] });
  expect(ids(cards)).toEqual(["b", "bc", "box:raw", "times"]);
  expect(cards.find((card) => card.id === "box:raw")).toMatchObject({ detail: "2 nodes", disabled: true });
  expect(notes.map((note) => note.text)).toEqual(["About nothing", "About another flow"]);
});

test("what is hidden takes its wires and its notes along", () => {
  const { cards, edges, notes } = built("flows/one.yaml", { folds: ["before:b"] });
  expect(ids(cards)).toEqual(["b", "bc", "times"]);
  expect(edges.map((edge) => `${edge.source}>${edge.target}`)).toEqual(["b>bc"]);
  expect(cards.find((card) => card.id === "b")?.folded).toEqual({ before: 2, after: 0 });
  expect(notes.map((note) => note.text)).toEqual(["About nothing", "About another flow"]);
});

test("a note stands in the frame of its node, or outside of every frame", () => {
  const places = (flow: string) => built(flow).notes.map(({ about, group }) => [about, group]);
  expect(places("flows/one.yaml")).toEqual([
    ["a", "raw"],
    [undefined, undefined],
    ["bc", undefined],
  ]);
  expect(places("")).toEqual([
    ["a", "one"],
    [undefined, undefined],
    ["bc", "two"],
  ]);
  expect(places("flows/two.yaml")).toEqual([]);
});

test("a search fades what it did not find, also while one of its hits is selected", () => {
  const faded = (options: Options) =>
    ids(built("flows/one.yaml", options).cards.filter((card) => "dimmed" in card && card.dimmed));
  expect(faded({ selected: ["times"] })).toEqual([]);
  expect(faded({ selected: ["a"] })).toEqual(["times"]);
  expect(faded({ selected: ["a"], lit: ["a", "times"] })).toEqual(["ab", "b", "bc"]);
  expect(faded({ collapsed: ["raw"], lit: ["a"] })).toEqual(["b", "bc", "times"]);
  expect(faded({ collapsed: ["raw"], lit: ["times"] })).toEqual(["b", "bc", "box:raw"]);
});
