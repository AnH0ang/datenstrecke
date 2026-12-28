import { describe, expect, test } from "vitest";

import type { Known } from "./carry";
import { graphDerive } from "./graph";
import { columnsLost } from "./impact";
import { columnLineage, type Hop } from "./lineage";

const columns = (...names: string[]) => Object.fromEntries(names.map((name) => [name, "Int64"]));
const nothing: Known = { schemas: {}, ops: {} };

/** A flow with one transform between `orders` and `out`, and a second input `people`. */
function lineage(transform: string, column: string, known: Partial<Known> = {}, dataset = "orders") {
  const flow = `
datasets:
  orders: {connection: files, path: orders.csv}
  people: {connection: files, path: people.csv}
transforms:
  step:
${transform.replaceAll(/^/gm, "    ")}
`;
  return columnLineage(graphDerive({ "flows/main.yaml": flow }), { dataset, column }, { ...nothing, ...known });
}
const query = (ops: string) =>
  `type: query\ninputs: {data: orders, people: people}\noutputs: {data: out}\nops:\n${ops}`;
const hops = (found: Hop[]) => found.map((hop) => `${hop.dataset}.${hop.column} ${hop.trace}`);

describe("the way of a column through the ops of a query", () => {
  const after = (ops: string, column: string, known: Partial<Known> = {}) =>
    hops(lineage(query(ops), column, known).after);

  test("a new name and a new column", () => {
    expect(after("- rename: {amount: paid}\n- with_columns: {tax: paid * 0.19, copy: paid}", "amount")).toEqual([
      "out.paid same",
      "out.tax made",
      "out.copy same",
    ]);
  });

  test("a column that is written over with something else ends", () => {
    expect(after('- with_columns: {amount: "0"}', "amount")).toEqual([]);
    expect(after("- with_columns: {amount: amount * 2}", "amount")).toEqual(["out.amount same"]);
  });

  test("a group keeps its keys and computes the rest", () => {
    const ops = "- group_by: {by: [kind], agg: {total: SUM(amount), n: COUNT(*)}}";
    expect(after(ops, "amount")).toEqual(["out.total made"]);
    expect(after(ops, "kind")).toEqual(["out.kind same"]);
  });

  test("new columns that a step names in its own way", () => {
    expect(after("- case: {into: size, when: [{if: amount > 5, then: big}], otherwise: small}", "amount")).toEqual([
      "out.amount same",
      "out.size made",
    ]);
    expect(after("- hash: {columns: [mail, name], suffix: _hash}", "mail")).toEqual([
      "out.mail same",
      "out.mail_hash made",
    ]);
    expect(after("- date_parts: {column: day, parts: [year, month]}", "day")).toEqual([
      "out.day same",
      "out.day_year made",
      "out.day_month made",
    ]);
    const window =
      "- window: {by: [kind], order: [day], add: {place: {function: rank}, sum: {function: sum, column: amount}}}";
    expect(after(window, "day")).toEqual(["out.day same", "out.place made"]);
    expect(after(window, "amount")).toEqual(["out.amount same", "out.sum made"]);
    expect(after(window, "kind")).toEqual(["out.kind same"]);
  });

  test("a rule chooses columns by their type and their name", () => {
    const schema = { price: "Float64", price_note: "String", day: "Date" };
    const known = { ops: { step: [schema, { ...schema, price_scaled: "Float64" }] } };
    const ops = "- scale: {columns: {type: number, name: ^price}, suffix: _scaled}";
    expect(after(ops, "price", known)).toEqual(["out.price same", "out.price_scaled made"]);
    expect(after(ops, "price_note", known)).toEqual(["out.price_note same"]);
    // Without the check nobody knows the types.
    expect(lineage(query(ops), "price").gapsAfter).toEqual([
      { node: "step", message: "Step 1 · scale chooses its columns by a rule that is not followed" },
    ]);
  });

  test("the values of a pivot are columns once the check knows them", () => {
    const ops = "- pivot: {on: kind, index: [id], values: amount}";
    const known = { ops: { step: [columns("id", "kind", "amount"), columns("id", "a", "b")] } };
    expect(after(ops, "amount", known)).toEqual(["out.a made", "out.b made"]);
    expect(after(ops, "id", known)).toEqual(["out.id same"]);
    expect(lineage(query(ops), "amount").gapsAfter[0]?.message).toContain("only known after a build");
  });

  test("a join brings the columns of the other table, and gives a taken name a suffix", () => {
    const known = {
      schemas: { orders: columns("id", "name"), people: columns("id", "name", "city") },
      ops: { step: [columns("id", "name"), columns("id", "name", "name_right", "city")] },
    };
    const ops = "- join: {with: people, on: [id], how: left}";
    const other = (column: string) => lineage(query(ops), column, known, "people");
    expect(hops(other("name").after)).toEqual(["out.name_right same"]);
    expect(hops(other("city").after)).toEqual(["out.city same"]);
    // The key of the other side is compared, and only the one from here is kept.
    expect(other("id").after).toEqual([]);
    expect(other("id").uses[0]?.places).toEqual([{ label: "Step 1 · join", text: "id" }]);
  });

  test("the conditions of a join name columns on both sides", () => {
    const ops = "- join: {with: people, on: [id], where: [{column: day, is: between, to: [from, until]}]}";
    const known = {
      schemas: { orders: columns("id", "day"), people: columns("id", "from", "until", "fee") },
      ops: { step: [columns("id", "day"), columns("id", "day", "from", "until", "fee")] },
    };
    const place = (text: string) => [{ label: "Step 1 · join", text }];
    expect(lineage(query(ops), "day", known).uses[0]?.places).toEqual(place("day"));
    const until = lineage(query(ops), "until", known, "people");
    expect([until.uses[0]?.places, hops(until.after)]).toEqual([place("until"), ["out.until same"]]);
    const fee = lineage(query(ops), "fee", known, "people");
    expect([fee.uses, hops(fee.after)]).toEqual([[], ["out.fee same"]]);
  });

  test("a comparison of rows looks at every column of both sides and gives the ones from here", () => {
    const flow = "type: compare_rows\ninputs: {data: orders, other: people}\noutputs: {data: out}";
    const from = (dataset: string) => {
      const found = lineage(flow, "name", {}, dataset);
      return [found.uses[0]?.places, hops(found.after)];
    };
    const places = [{ label: "compare_rows", text: "name" }];
    expect(from("orders")).toEqual([places, ["out.name same"]]);
    expect(from("people")).toEqual([places, []]);
  });

  test("regular steps of time keep their keys and compute their values", () => {
    const ops = "- resample: {column: day, every: week, by: [kind], values: {amount: {aggregate: sum, fill: zero}}}";
    expect(after(ops, "day")).toEqual(["out.day same"]);
    expect(after(ops, "kind")).toEqual(["out.kind same"]);
    expect(after(ops, "amount")).toEqual(["out.amount made"]);
    expect(after(ops, "note")).toEqual([]);
  });

  test("a date is moved in its place, or into a new column", () => {
    const inPlace = "- date_shift: {column: day, by: delay, unit: working_day}";
    expect(after(inPlace, "day")).toEqual(["out.day same"]);
    expect(after(inPlace, "delay")).toEqual(["out.delay same", "out.day made"]);
    const beside = "- date_shift: {column: day, by: 3, into: due}";
    expect(after(beside, "day")).toEqual(["out.day same", "out.due made"]);
    expect(after(beside, "due")).toEqual([]);
  });

  test("the parts of an address and of a list", () => {
    const link = "- url_parts: {column: link, parts: [host], params: [utm_source]}";
    expect(after(link, "link")).toEqual(["out.link same", "out.link_host made", "out.link_utm_source made"]);
    const named = "- url_parts: {column: link, parts: [host], params: [campaign], prefix: from_}";
    expect(after(named, "link")).toEqual(["out.link same", "out.from_host made", "out.from_campaign made"]);
    const mail = "- email_parts: {column: mail}";
    expect(after(mail, "mail")).toEqual(["out.mail same", "out.mail_name made", "out.mail_domain made"]);
    expect(after(mail, "link")).toEqual(["out.link same"]);
    expect(after("- from_list: {column: tags, take: first}", "tags")).toEqual(["out.tags same"]);
    expect(after("- from_list: {column: tags, take: first, into: tag}", "tags")).toEqual([
      "out.tags same",
      "out.tag made",
    ]);
  });

  test("a group of a filled column is named and goes into nothing else", () => {
    const found = lineage(query("- fill_null: {columns: [amount], strategy: median, by: [kind]}"), "kind");
    expect(found.uses[0]?.places).toEqual([{ label: "Step 1 · fill_null", text: "kind" }]);
    expect(hops(found.after)).toEqual(["out.kind same"]);
  });

  test("a step that is switched off counts for nothing", () => {
    const found = lineage(query("- filter: amount > 5\n  enabled: false\n- select: [id, amount]"), "amount");
    expect(found.uses[0]?.places).toEqual([{ label: "Step 2 · select", text: "amount" }]);
  });

  test("the rows that a join leaves out keep their columns", () => {
    const flow = `type: join
inputs: {data: orders, other: people}
outputs: {data: out, unmatched_other: lonely}
on: [id]`;
    expect(hops(lineage(flow, "city", {}, "people").after)).toEqual(["out.city same", "lonely.city same"]);
  });
});

const FLOW = `
datasets:
  orders: {connection: files, path: orders.csv}
  report: {connection: files, path: report.csv}
  totals: {checks: [{unique: [kind]}, {expr: total > 0}]}
transforms:
  clean: {type: filter, inputs: {data: orders}, outputs: {data: kept}, where: amount > 0}
  sum_up:
    type: sql
    inputs: {k: kept}
    outputs: {data: totals}
    query: SELECT kind, SUM(amount) AS total, COUNT(*) AS n FROM k GROUP BY kind
  send: {type: sync, inputs: {data: totals}, outputs: {data: report}}
  learn: {type: train, inputs: {data: totals}, outputs: {model: clever}, target: total}
  score: {type: predict, inputs: {model: clever, data: totals}, outputs: {data: scored}}
  tidy: {type: python, inputs: {t: scored}, outputs: {data: tidied}, function: steps.tidy:tidy}
`;
const KNOWN: Known = {
  schemas: {
    orders: columns("id", "kind", "amount"),
    kept: columns("id", "kind", "amount"),
    totals: columns("kind", "total", "n"),
    report: columns("kind", "total", "n"),
    scored: columns("kind", "total", "n", "prediction"),
    tidied: columns("kind", "prediction"),
  },
  ops: {},
};
const graph = graphDerive({ "flows/main.yaml": FLOW });

describe("the way of a column through a project", () => {
  test("down to every dataset, and through a model", () => {
    const found = columnLineage(graph, { dataset: "orders", column: "amount" }, KNOWN);
    expect(hops(found.after)).toEqual([
      "kept.amount same",
      "totals.total made",
      "report.total made",
      "clever. made",
      "scored.total made",
      "scored.prediction made",
    ]);
    expect(found.uses.map(({ node, places }) => `${node}: ${places.map((place) => place.label).join()}`)).toEqual([
      "clean: filter",
      "sum_up: SQL",
      "totals: Check · expr",
      "learn: target",
    ]);
    expect(found.gapsAfter).toEqual([{ node: "tidy", message: "It runs Python code, which is not followed" }]);
  });

  test("up to the source, with the transform on the way", () => {
    const found = columnLineage(graph, { dataset: "report", column: "total" }, KNOWN);
    expect(found.before.map((hop) => `${hop.dataset}.${hop.column} ${hop.trace} via ${hop.via}`)).toEqual([
      "totals.total same via send",
      "kept.amount made via sum_up",
      "orders.amount made via clean",
    ]);
    expect(found.gapsBefore).toEqual([]);
  });

  test("a prediction comes from the features and from the model", () => {
    const { before } = columnLineage(graph, { dataset: "scored", column: "prediction" }, KNOWN);
    expect(hops(before)).toEqual([
      "clever. made",
      "totals.kind made",
      "totals.n made",
      "totals.total made",
      "kept.kind made",
      "kept.amount made",
      "orders.kind made",
      "orders.amount made",
    ]);
  });

  test("a count comes from no column, and code is not guessed", () => {
    const counted = columnLineage(graph, { dataset: "totals", column: "n" }, KNOWN);
    expect([counted.before, counted.gapsBefore]).toEqual([[], []]);
    const found = columnLineage(graph, { dataset: "tidied", column: "prediction" }, KNOWN);
    expect([found.before, found.gapsBefore]).toEqual([
      [],
      [{ node: "tidy", message: "It runs Python code, which is not followed" }],
    ]);
  });
});

describe("what a branch takes away", () => {
  const branch = (change: (flow: string) => string, schemas: Known["schemas"]) => ({
    graph: graphDerive({ "flows/main.yaml": change(FLOW) }),
    known: { schemas: { ...KNOWN.schemas, ...schemas }, ops: {} },
  });
  const today = { graph, known: KNOWN };

  test("nothing on a branch with the same columns", () => {
    expect(
      columnsLost(
        today,
        branch((flow) => flow, {}),
      ),
    ).toEqual({ losses: [], unknown: [] });
  });

  test("a column that is gone, with its readers and where it goes missing too", () => {
    const later = branch((flow) => flow.replace("SUM(amount) AS total", "SUM(amount) AS spend"), {
      totals: columns("kind", "spend", "n"),
      report: columns("kind", "spend", "n"),
      scored: columns("kind", "spend", "n", "prediction"),
    });
    const { losses } = columnsLost(today, later);
    expect(losses).toHaveLength(1);
    const [loss] = losses;
    expect([loss?.dataset, loss?.column, loss?.before, loss?.after]).toEqual(["totals", "total", "Int64", ""]);
    expect(loss?.readers.map(({ node, now }) => [node, now])).toEqual([
      // Its check still names the column.
      ["totals", "reads"],
      ["learn", "reads"],
      ["tidy", "unknown"],
    ]);
    expect(loss?.along).toEqual([
      { dataset: "report", column: "total", external: true },
      { dataset: "scored", column: "total", external: false },
    ]);
  });

  test("a model goes on expecting a column until it learns again", () => {
    const without = branch((flow) => flow.replace(", COUNT(*) AS n", ""), {
      totals: columns("kind", "total"),
      report: columns("kind", "total"),
      scored: columns("kind", "total", "prediction"),
    });
    const readers = (state: typeof without) =>
      columnsLost(today, state).losses[0]?.readers.map(({ node, now, kept }) => [node, now, kept]);
    expect(readers(without)).toEqual([
      ["learn", "changed", true],
      ["score", "reads", true],
      ["tidy", "unknown", false],
    ]);
    const always = branch(
      (flow) => flow.replace(", COUNT(*) AS n", "").replace("target: total", "target: total, rebuild: auto"),
      without.known.schemas,
    );
    expect(readers(always)?.slice(0, 2)).toEqual([
      ["learn", "changed", false],
      ["score", "changed", false],
    ]);
  });

  test("a type that changes, and a reader that is adapted on the branch", () => {
    const text = (names: Record<string, string>) => ({ ...names, amount: "String" });
    const later = branch((flow) => flow.replace("where: amount > 0", "where: id > 0"), {
      orders: text(KNOWN.schemas.orders!),
      kept: text(KNOWN.schemas.kept!),
    });
    const { losses } = columnsLost(today, later);
    expect(losses.map(({ dataset, column, after }) => [dataset, column, after])).toEqual([
      ["orders", "amount", "String"],
    ]);
    expect(losses[0]?.readers.map(({ node, now }) => [node, now])).toEqual([
      ["clean", "changed"],
      ["sum_up", "reads"],
    ]);
  });

  test("a dataset that is gone, and one that is not known yet", () => {
    const later = branch((flow) => flow.replace(/ {2}send: .*\n/, "").replace(/ {2}report: .*\n/, ""), {});
    delete (later.known.schemas as Partial<Known["schemas"]>).tidied;
    const { losses, unknown } = columnsLost(today, later);
    expect(losses.map(({ dataset, whole, along }) => [dataset, whole, along.length])).toEqual([["report", true, 1]]);
    expect(unknown).toEqual(["tidied"]);
  });
});

test("a model without a target learns from every column that it does not leave out", () => {
  const train = `type: train_clusters
inputs: {data: orders}
outputs: {model: groups}
algorithm: name
exclude: [id]
names: {1: name}
prepare: {amount: {scale: robust}}`;
  const known = { schemas: { orders: columns("id", "name", "amount") } };
  const from = (column: string) => {
    const { uses, after, gapsAfter } = lineage(train, column, known);
    return [uses[0]?.places.map((place) => place.label), hops(after), gapsAfter];
  };
  expect(from("amount")).toEqual([["prepare", "Feature"], ["groups. made"], []]);
  // The algorithm and the names of the clusters only look like the column.
  expect(from("name")).toEqual([["Feature"], ["groups. made"], []]);
  expect(from("id")).toEqual([undefined, [], []]);
});

test("a forecast learns from the columns that it names, and from no other", () => {
  const train = `type: train_forecast
inputs: {data: orders}
outputs: {model: ahead}
target: amount
time: day
series: [shop]
known: [offer]
horizon: 7
season: 7`;
  const known = { schemas: { orders: columns("amount", "day", "shop", "offer", "season", "note") } };
  const from = (column: string) => lineage(train, column, known).uses[0]?.places.map((place) => place.label);
  expect(["amount", "day", "shop", "offer"].map(from)).toEqual([
    ["target", "Feature"],
    ["time", "Feature"],
    ["series", "Feature"],
    ["known", "Feature"],
  ]);
  // The season is a number of days here, whatever the table calls a column.
  expect([from("season"), from("note")]).toEqual([undefined, undefined]);
});

test("the settings of a feature name its column", () => {
  const train = `type: train
inputs: {data: orders}
outputs: {model: clever}
target: paid
select: 5
prepare: {amount: {missing: mean}}`;
  const known = { schemas: { orders: columns("amount", "paid") } };
  expect(lineage(train, "amount", known).uses[0]?.places).toEqual([
    { label: "prepare", text: "amount" },
    { label: "Feature", text: "amount" },
  ]);
});

describe("a check that looks up values in another dataset", () => {
  const text = `
datasets:
  stations: {connection: files, path: stations.csv, checks: [{unique: [id]}]}
  trips:
    connection: files
    path: trips.csv
    checks:
      - exists_in: {dataset: stations, columns: {start: id}}
`;
  const state = (flow: string, ...found: string[]) => ({
    graph: graphDerive({ "flows/main.yaml": flow }),
    known: { schemas: { stations: columns(...found), trips: columns("start", "id") }, ops: {} },
  });
  const today = state(text, "id", "name");
  const uses = (dataset: string, column: string) =>
    columnLineage(today.graph, { dataset, column }, today.known).uses.map(({ node, places }) => [node, places]);

  test("uses the columns of both", () => {
    const place = (kind: string, name: string) => [{ label: `Check · ${kind}`, text: name }];
    expect(uses("stations", "id")).toEqual([
      ["stations", place("unique", "id")],
      ["trips", place("exists_in", "id")],
    ]);
    expect(uses("trips", "start")).toEqual([["trips", place("exists_in", "start")]]);
    // The column of the other dataset has the same name as this one.
    expect(uses("trips", "id")).toEqual([]);
  });

  test("still needs a column that a branch takes away", () => {
    const readers = (flow: string) =>
      columnsLost(today, state(flow, "name")).losses[0]?.readers.map(({ node, now }) => [node, now]);
    expect(readers(text)).toEqual([
      ["stations", "reads"],
      ["trips", "reads"],
    ]);
    const without = text.replace(/ {4}checks:\n.*\n/, "").replace(", checks: [{unique: [id]}]", "");
    expect(readers(without)).toEqual([
      ["stations", "changed"],
      ["trips", "changed"],
    ]);
  });
});
