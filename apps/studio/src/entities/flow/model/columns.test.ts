import { readFileSync } from "node:fs";
import { describe, expect, test } from "vitest";

import { columnCarry, columnRename, type Known } from "./carry";
import { columnEdits, editsApply } from "./columns";
import { fileParse, type Files, graphDerive, type Value } from "./graph";
import { renamesFind, renamesMerge } from "./renames";

const FILE = "flows/main.yaml";
const shown = (edits: ReturnType<typeof columnEdits>) =>
  edits.map((item) => `${item.node} · ${item.label}: ${item.before} → ${item.after}`);
const parsed = (files: Files) => fileParse(files[FILE] ?? "").value as Record<string, Record<string, never>>;

const FLOW = `
datasets:
  orders:
    connection: files
    path: orders.csv
  totals:
    columns: {spend: What they paid}   # in euros
    checks:
      - not_null: [spend]
      - expr: spend >= 0
      - accepted_values: {kind: [spend]}
      - drift: {against: previous, bounds: {spend: {measure: psi, max: 1}}}
transforms:
  add_up:
    type: query
    inputs: {data: orders}
    outputs: {data: totals}
    ops:
      - with_columns:
          # What was refunded does not count.
          spend: amount - COALESCE(refund, 0)
      - filter: spend > 0 AND kind <> 'spend'
      - sort: [spend DESC NULLS LAST]
      - join: {with: spend, on: [spend]}
  rank:
    type: python
    inputs: {t: totals}
    outputs: {data: ranked}
    params: {column: spend}
    code: |
      def rank(t: pl.LazyFrame, column: str) -> pl.LazyFrame:
          return t.sort("spend")  # by spend
`;

describe("find and replace", () => {
  test("finds every place that means the column, and no other text", () => {
    const edits = columnEdits(graphDerive({ [FILE]: FLOW }), "spend", "paid");
    expect(shown(edits)).toEqual([
      "add_up · Step 1 · with_columns: spend → paid",
      "add_up · Step 2 · filter: spend > 0 AND kind <> 'spend' → paid > 0 AND kind <> 'spend'",
      "add_up · Step 3 · sort: spend DESC NULLS LAST → paid DESC NULLS LAST",
      "add_up · Step 4 · join: spend → paid",
      "rank · params: spend → paid",
      expect.stringContaining('t.sort("paid")  # by spend'),
      "totals · Description: spend → paid",
      "totals · Check · not_null: spend → paid",
      "totals · Check · expr: spend >= 0 → paid >= 0",
      "totals · Check · drift: spend → paid",
    ]);
  });

  test("the edits keep comments, and only the chosen ones are written", () => {
    const files = { [FILE]: FLOW };
    const edits = columnEdits(graphDerive(files), "spend", "paid");
    const after = editsApply(files, edits)[FILE]!;
    expect(after).toContain("columns: {paid: What they paid} # in euros");
    expect(after).toContain("# What was refunded does not count.\n          paid: amount - COALESCE(refund, 0)");
    expect(after).toContain("join: {with: spend, on: [paid]}");
    expect(after).toContain(
      '      def rank(t: pl.LazyFrame, column: str) -> pl.LazyFrame:\n          return t.sort("paid")',
    );
    expect(editsApply(files, edits.slice(1, 2))[FILE]).toBe(FLOW.replace("filter: spend > 0", "filter: paid > 0"));
  });

  test("the columns of the examples are found, and the files stay valid", () => {
    for (const name of ["sources", "demand", "maintenance", "triage", "reports"]) {
      const files = { [FILE]: readFileSync(`../../examples/bikeshare/flows/${name}.yaml`, "utf8") };
      const edits = columnEdits(graphDerive(files), "bike_id", "bike");
      const after = editsApply(files, edits);
      expect(graphDerive(after).broken).toEqual({});
      expect(columnEdits(graphDerive(after), "bike_id", "bike")).toEqual([]);
    }
  });
});

/** Carries a rename from `t` through one query with these steps. */
function query(ops: string, known: Partial<Known> = {}, other = "") {
  const files = {
    [FILE]: `
datasets:
  t: {connection: files, path: t.csv}
  u: {connection: files, path: u.csv}
transforms:
  q:
    type: query
    inputs: {data: t, u: u}
    outputs: {data: out}
    ops: ${ops}
  after:
    type: query
    inputs: {data: out}
    outputs: {data: end}
    ops: [{select: [id, spend, spend_right]}]
${other}`,
  };
  const { edits, notes } = columnCarry(graphDerive(files), "t", "spend", "paid", { schemas: {}, ops: {}, ...known });
  const value = parsed(editsApply(files, edits)).transforms as unknown as Record<string, { ops: unknown[] }>;
  return { ops: value.q!.ops, last: (value.after!.ops[0] as { select: string[] }).select, notes };
}

describe("a renamed column", () => {
  test("is followed until a step leaves it out or makes it anew", () => {
    expect(query("[{filter: spend > 1}, {drop: [id]}]").last).toEqual(["id", "paid", "spend_right"]);
    expect(query("[{drop: [spend]}]")).toMatchObject({
      ops: [{ drop: ["paid"] }],
      last: ["id", "spend", "spend_right"],
    });
    expect(query("[{rename: {spend: x}}, {filter: spend > 1}]").ops).toEqual([
      { rename: { paid: "x" } },
      { filter: "spend > 1" },
    ]);
    expect(query("[{group_by: {by: [id], agg: {spend: SUM(spend)}}}, {filter: spend > 1}]")).toMatchObject({
      ops: [{ group_by: { by: ["id"], agg: { spend: "SUM(paid)" } } }, { filter: "spend > 1" }],
      last: ["id", "spend", "spend_right"],
    });
  });

  test.each([
    [
      "{case: {into: size, when: [{if: spend > 9, then: spend}], otherwise: {expr: spend / 2}}}",
      { case: { into: "size", when: [{ if: "paid > 9", then: "spend" }], otherwise: { expr: "paid / 2" } } },
    ],
    [
      "{map_values: {column: spend, to: {spend: a}, into: b}}",
      { map_values: { column: "paid", to: { spend: "a" }, into: "b" } },
    ],
    [
      "{window: {by: [id], order: [spend DESC], add: {spend: {function: lag, column: spend}}}}",
      { window: { by: ["id"], order: ["paid DESC"], add: { spend: { function: "lag", column: "paid" } } } },
    ],
    ["{top: {rows: 3, by: [spend], order: [spend DESC]}}", { top: { rows: 3, by: ["paid"], order: ["paid DESC"] } }],
    [
      "{round: {columns: {type: number, name: spend, except: [spend]}}}",
      { round: { columns: { type: "number", name: "spend", except: ["paid"] } } },
    ],
    [
      "{replace: {columns: [spend], find: spend, to: spend}}",
      { replace: { columns: ["paid"], find: "spend", to: "spend" } },
    ],
    [
      "{split_column: {column: spend, by: spend, into: [spend, b]}}",
      { split_column: { column: "paid", by: "spend", into: ["spend", "b"] } },
    ],
    [
      "{date_diff: {from: spend, to: 'DATE_TRUNC(spend)', into: days}}",
      { date_diff: { from: "paid", to: "DATE_TRUNC(paid)", into: "days" } },
    ],
    ["{distance: {from: [spend, 1.5], to: [2, spend]}}", { distance: { from: ["paid", 1.5], to: [2, "paid"] } }],
    [
      "{across: {columns: [spend], expression: '{column} / spend'}}",
      { across: { columns: ["paid"], expression: "{column} / paid" } },
    ],
    ["{filter: {where: spend > 1, rest: spend}}", { filter: { where: "paid > 1", rest: "spend" } }],
    [
      "{join_near: {with: u, at: [spend, id], to: [spend, id]}}",
      { join_near: { with: "u", at: ["paid", "id"], to: ["spend", "id"] } },
    ],
    ["{join_fuzzy: {with: u, on: spend, to: spend}}", { join_fuzzy: { with: "u", on: "paid", to: "spend" } }],
    [
      "{join: {with: u, on: [id], where: [{column: spend, is: less, to: spend}, {column: id, is: between, to: [id, spend]}]}}",
      {
        join: {
          with: "u",
          on: ["id"],
          where: [
            { column: "paid", is: "less", to: "spend" },
            { column: "id", is: "between", to: ["id", "spend"] },
          ],
        },
      },
    ],
    [
      "{join: {with: u, on: [spend], where: [{column: spend, is: less, to: id}]}}",
      {
        join: {
          with: "u",
          left_on: ["paid"],
          right_on: ["spend"],
          where: [{ column: "paid", is: "less", to: "id" }],
        },
      },
    ],
    [
      "{resample: {column: id, every: spend, values: {spend: {aggregate: sum, fill: spend}}}}",
      { resample: { column: "id", every: "spend", values: { paid: { aggregate: "sum", fill: "spend" } } } },
    ],
    [
      "{date_shift: {column: spend, by: spend, unit: spend, into: spend}}",
      { date_shift: { column: "paid", by: "paid", unit: "spend", into: "spend" } },
    ],
    [
      "{url_parts: {column: spend, parts: [spend], params: [spend], prefix: spend}}",
      { url_parts: { column: "paid", parts: ["spend"], params: ["spend"], prefix: "spend" } },
    ],
    [
      "{from_list: {column: spend, take: spend, separator: spend, value: spend, into: spend}}",
      { from_list: { column: "paid", take: "spend", separator: "spend", value: "spend", into: "spend" } },
    ],
    [
      "{fill_null: {columns: [id], strategy: median, by: [spend]}}",
      { fill_null: { columns: ["id"], strategy: "median", by: ["paid"] } },
    ],
  ])("is found in %s", (step, expected) => {
    expect(query(`[${step}]`).ops).toEqual([expected]);
  });

  test("carries the columns that are named after it along", () => {
    const last = (steps: string, names: string) => query(`[${steps}, {select: ${names}}]`).ops.at(-1);
    expect(last("{date_parts: {column: spend, parts: [year]}}", "[spend_year, year]")).toEqual({
      select: ["paid_year", "year"],
    });
    expect(last("{outliers: {columns: [spend]}}", "[spend, spend_outlier]")).toEqual({
      select: ["paid", "paid_outlier"],
    });
    expect(last("{scale: {columns: [spend], suffix: _z}}", "[spend_z]")).toEqual({ select: ["paid_z"] });
    expect(last("{url_parts: {column: spend, parts: [host], params: [id]}}", "[spend_host, spend_id]")).toEqual({
      select: ["paid_host", "paid_id"],
    });
    expect(last("{email_parts: {column: spend}}", "[spend_domain]")).toEqual({ select: ["paid_domain"] });
    expect(last("{email_parts: {column: spend, prefix: x}}", "[xdomain, spend_domain]")).toEqual({
      select: ["xdomain", "spend_domain"],
    });
  });

  test("is there after regular steps only when a value is made of it", () => {
    expect(query("[{resample: {column: id, values: {spend: {aggregate: sum}}}}]").last[1]).toBe("paid");
    expect(query("[{resample: {column: id, values: {x: {aggregate: sum}}}}]").last[1]).toBe("spend");
  });

  test("changes the other side of the conditions of a join", () => {
    const flow = `
datasets:
  t: {connection: files, path: t.csv}
  u: {connection: files, path: u.csv}
transforms:
  one:
    type: query
    inputs: {data: u, t: t}
    outputs: {data: a}
    ops: [{join: {with: t, on: [spend], where: [{column: spend, is: between, to: [id, spend]}]}}]
  two:
    type: join
    inputs: {data: u, other: t}
    outputs: {data: b}
    where: [{column: spend, is: less, to: spend}]
`;
    const files = { [FILE]: flow };
    const { edits } = columnCarry(graphDerive(files), "t", "spend", "paid", { schemas: {}, ops: {} });
    const { one, two } = parsed(editsApply(files, edits)).transforms as unknown as Record<string, Value>;
    expect((one!.ops as Value[])[0]!.join).toMatchObject({
      left_on: ["spend"],
      right_on: ["paid"],
      where: [{ column: "spend", is: "between", to: ["id", "paid"] }],
    });
    expect(two!.where).toEqual([{ column: "spend", is: "less", to: "paid" }]);
  });

  test("has the new name in the rows that a step leaves out", () => {
    const flow = `
datasets:
  t: {connection: files, path: t.csv}
transforms:
  q:
    type: query
    inputs: {data: t}
    outputs: {data: out, rest: small}
    ops: [{filter: {where: id > 1, rest: rest}}, {drop: [spend]}]
  after:
    type: query
    inputs: {data: small}
    outputs: {data: end}
    ops: [{sort: [spend]}]
`;
    const { edits } = columnCarry(graphDerive({ [FILE]: flow }), "t", "spend", "paid", { schemas: {}, ops: {} });
    expect(shown(edits)).toEqual(["q · Step 2 · drop: spend → paid", "after · Step 1 · sort: spend → paid"]);
  });

  test("is followed through steps with a comment, whatever stands first, and past steps that are left out", () => {
    // The comment is only the name of the column by chance.
    expect(query("[{comment: spend, group: spend, filter: spend > 1}]").ops).toEqual([
      { comment: "spend", group: "spend", filter: "paid > 1" },
    ]);
    expect(query("[{drop: [spend], enabled: false}, {filter: spend > 1}]")).toMatchObject({
      ops: [{ drop: ["paid"], enabled: false }, { filter: "paid > 1" }],
      last: ["id", "paid", "spend_right"],
    });
    expect(query("[{join: {with: u, on: [spend], how: right}, enabled: false}]").last).toEqual([
      "id",
      "paid",
      "spend_right",
    ]);
  });

  test("that is computed again is still the same column", () => {
    expect(query("[{with_columns: {spend: 'COALESCE(spend, 0)'}}]")).toMatchObject({
      ops: [{ with_columns: { paid: "COALESCE(paid, 0)" } }],
      last: ["id", "paid", "spend_right"],
    });
  });

  test("as the key of a join names both sides", () => {
    expect(query("[{join: {with: u, on: [id, spend], how: left}}]")).toMatchObject({
      ops: [{ join: { with: "u", left_on: ["id", "paid"], right_on: ["id", "spend"], how: "left" } }],
      last: ["id", "paid", "spend_right"],
    });
    const right = query("[{join: {with: u, on: [spend], how: right}}]");
    expect(right.last).toEqual(["id", "spend", "spend_right"]);
    const full = query("[{join: {with: u, on: [spend], how: full}}]");
    expect(full.ops).toEqual([{ join: { with: "u", on: ["spend"], how: "full" } }]);
    expect(full.notes[0]?.message).toContain("Rename it in u too");
  });

  test("gives up its name in a join, so that the other side needs no suffix", () => {
    const schemas = { u: { id: "Int64", spend: "Int64" } };
    const ops = { q: [{ id: "Int64", spend: "Int64" }] };
    expect(query("[{join: {with: u, on: [id]}}]", { schemas, ops }).last).toEqual(["id", "paid", "spend"]);
  });

  test("is reported where rows of two tables are put together", () => {
    const schemas = { u: { spend: "Int64" } };
    expect(query("[{concat: {with: [u]}}]", { schemas }).notes[0]?.message).toContain("on one side only");
    expect(query("[{concat: {with: [u]}}]", { schemas: { u: { id: "Int64" } } }).notes).toEqual([]);
    expect(query("[{compare_rows: {with: u}}]", { schemas }).notes[0]?.message).toContain("on one side only");
    expect(query("[{unpivot: {on: [spend], index: [id]}}]").notes[0]?.message).toContain(
      "spend becomes paid in the rows",
    );
  });

  test("is followed through SQL, by the table that it belongs to", () => {
    const sql = (text: string, schemas = {}) => {
      const files = {
        [FILE]: `
datasets: {t: {connection: f, path: t.csv}, u: {connection: f, path: u.csv}}
transforms:
  s: {type: sql, inputs: {t: t, u: u}, outputs: {data: out}, query: "${text}"}
  e: {type: split, inputs: {data: out}, outputs: {a: a, b: b}, into: {a: 0.5, b: 0.5}, by: [spend]}
`,
      };
      const { edits } = columnCarry(graphDerive(files), "t", "spend", "paid", { schemas, ops: {} });
      return edits.map((item) => item.after);
    };
    expect(sql("SELECT x.spend, u.spend AS other FROM t x JOIN u ON x.id = u.id")).toEqual([
      "SELECT x.paid, u.spend AS other FROM t x JOIN u ON x.id = u.id",
      "paid",
    ]);
    expect(sql("SELECT SUM(spend) AS spend FROM t")).toEqual(["SELECT SUM(paid) AS spend FROM t"]);
    expect(sql("SELECT spend FROM t, u", { u: { spend: "Int64" } })).toEqual([]);
    // The result has the column of the other table, so what comes after it keeps the name.
    expect(sql("SELECT u.spend FROM t JOIN u ON t.spend = u.spend")).toEqual([
      "SELECT u.spend FROM t JOIN u ON t.paid = u.spend",
    ]);
    expect(sql("SELECT t.* FROM t")).toEqual(["paid"]);
  });

  test("is left to a person where only one side of a model or of a function has it", () => {
    const files = {
      [FILE]: `
datasets: {t: {connection: f, path: t.csv}, u: {connection: f, path: u.csv}}
transforms:
  fit: {type: train, inputs: {data: u}, outputs: {model: m}, target: y, estimator: e}
  score: {type: predict, inputs: {model: m, data: t}, outputs: {data: scored}}
  both:
    type: python
    inputs: {t: t, u: u}
    outputs: {a: a, b: b}
    code: |
      def both(t: pl.LazyFrame, u: pl.LazyFrame) -> pl.LazyFrame:
          return t.join(u, on="x")
  after: {type: query, inputs: {data: a}, outputs: {data: end}, ops: [{select: [x]}]}
`,
    };
    const known = { schemas: { t: { x: "Int64", id: "Int64" }, u: { x: "Int64", y: "Int64" } }, ops: {} };
    const one = columnCarry(graphDerive(files), "t", "x", "z", known);
    expect(one.notes.map((note) => note.node).toSorted()).toEqual(["both", "score"]);
    expect(one.edits).toEqual([]);
    // A column that the model never saw can be renamed.
    expect(columnCarry(graphDerive(files), "t", "id", "z", known).notes.map((note) => note.node)).toEqual(["both"]);
  });

  test("is found in the features of a model without a target, and not in the names of its clusters", () => {
    const files = {
      [FILE]: `
datasets: {t: {connection: f, path: t.csv}}
transforms:
  group:
    type: train_clusters
    inputs: {data: t}
    outputs: {model: groups}
    algorithm: spend
    exclude: [spend]
    prepare: {spend: {scale: robust}}
    names: {1: spend}
`,
    };
    const { edits } = columnCarry(graphDerive(files), "t", "spend", "paid", { schemas: {}, ops: {} });
    expect(parsed(editsApply(files, edits)).transforms?.group).toMatchObject({
      algorithm: "spend",
      exclude: ["paid"],
      prepare: { paid: { scale: "robust" } },
      names: { "1": "spend" },
    });
  });

  test("is renamed in a forecast, but not in its settings that are no columns", () => {
    const files = {
      "flows/main.yaml": `
datasets: {t: {connection: f, path: t.csv}}
transforms:
  learn:
    type: train_forecast
    inputs: {data: t}
    outputs: {model: ahead}
    target: naive
    time: day
    series: [linear]
    algorithms: [naive, linear]
  go: {type: forecast, inputs: {model: ahead, data: t}, outputs: {data: coming}}
`,
    };
    const { edits, notes } = columnCarry(graphDerive(files), "t", "linear", "shop", { schemas: {}, ops: {} });
    expect(parsed(editsApply(files, edits)).transforms?.learn).toMatchObject({
      series: ["shop"],
      algorithms: ["naive", "linear"],
    });
    expect(notes).toEqual([]);
  });

  test("is followed through a whole project", () => {
    const names = ["features", "model"];
    const files = Object.fromEntries(
      names.map((name) => [`flows/${name}.yaml`, readFileSync(`../../examples/churn/flows/${name}.yaml`, "utf8")]),
    );
    const { edits } = columnCarry(graphDerive(files), "events", "customer_id", "customer", { schemas: {}, ops: {} });
    const after = editsApply(files, edits)["flows/features.yaml"]!;
    expect(after).toContain("by: [customer]");
    expect(after).toContain("left_on: [customer_id], right_on: [customer]");
  });
});

test("a column is renamed where it is made", () => {
  const files = {
    [FILE]: `
datasets:
  typed: {values: {types: {a: Int64}, rows: [[1]]}}
transforms:
  q: {type: query, inputs: {data: typed}, outputs: {data: one}, ops: [{rename: {a: spend}}]}
  r: {type: sql, inputs: {t: one}, outputs: {data: two}, query: SELECT * FROM t}
`,
  };
  const graph = graphDerive(files);
  const ops = (dataset: string, from: string) =>
    columnRename(graph, dataset, from, "paid")?.map((item) => ("value" in item ? item.value : item.key));
  expect(ops("one", "spend")).toEqual([{ a: "paid" }]);
  expect(ops("one", "b")).toEqual([{ a: "spend", b: "paid" }]);
  expect(ops("two", "spend")).toBeUndefined();
  const known = { schemas: {}, ops: {} };
  const typed = editsApply(files, [
    ...columnRename(graph, "typed", "a", "b")!,
    ...columnCarry(graph, "typed", "a", "b", known).edits,
  ])[FILE];
  expect(typed).toContain("types: {b: Int64}");
  expect(typed).toContain("rename: {b: spend}");
});

describe("the settings of a model", () => {
  const files = {
    [FILE]: `
datasets:
  t: {connection: files, path: t.csv}
transforms:
  cut:
    type: split
    inputs: {data: t}
    outputs: {old: old, new: new}
    into: {old: 0.8, new: 0.2}
    order: day
  fit:
    type: train_auto
    inputs: {data: old}
    outputs: {model: m}
    target: label
    algorithms: [linear, day]
    validation: {folds: 3, by: [day]}
    weight: day
    monotonic: {day: increasing}
    prepare: {day: {parts: [day], missing: constant, fill: day}}
    select: day
    metric: day
  measure:
    type: evaluate
    inputs: {model: m, data: new}
    outputs: {evaluation: e}
    metrics: ["day:day", day]
  score: {type: predict, inputs: {model: m, data: t}, outputs: {data: scored}}
  keep: {type: query, inputs: {data: scored}, outputs: {data: kept}, ops: [{select: [day, prediction]}]}
`,
  };
  const graph = graphDerive(files);
  const after = (edits: ReturnType<typeof columnEdits>) => parsed(editsApply(files, edits)).transforms;

  test("take a new name where they name a column, and nowhere else", () => {
    const renamed = {
      cut: { order: "date" },
      fit: {
        algorithms: ["linear", "day"],
        validation: { folds: 3, by: ["date"] },
        weight: "date",
        monotonic: { date: "increasing" },
        prepare: { date: { parts: ["day"], missing: "constant", fill: "day" } },
        select: "day",
        metric: "day",
      },
      measure: { metrics: ["day:day", "day"] },
    };
    expect(after(columnEdits(graph, "day", "date"))).toMatchObject(renamed);
    const carried = columnCarry(graph, "t", "day", "date", { schemas: {}, ops: {} });
    expect(after(carried.edits)).toMatchObject({ ...renamed, keep: { ops: [{ select: ["date", "prediction"] }] } });
  });

  test("a column that only divides or weighs the rows is not one that the model needs", () => {
    const one = (validation: string) => {
      const text = files[FILE]!.replace("{folds: 3, by: [day]}", validation).replace("weight: day", "weight: w");
      const schema = { id: "Int64", day: "Date", w: "Float64", label: "Boolean" };
      const known = { schemas: { t: schema, old: schema, new: schema }, ops: {} };
      // Only the rows to score get another name, so the model and its rows no longer agree.
      return columnCarry(graphDerive({ [FILE]: text }), "new", "day", "date", known).notes.length;
    };
    expect([one("{folds: 3, order: day}"), one("{folds: 3}")]).toEqual([0, 1]);
  });
});

describe("checks", () => {
  const flow = `
datasets:
  orders: {connection: files, path: orders.csv}
  totals:
    checks:
      - statistic: {column: spend, name: min, min: 0, warn: {min: 5}}
      - usual: {name: sum, column: spend}
      - exists_in: {dataset: spend, columns: {spend: spend}}
        tolerance: {share: 0.1}
transforms:
  add_up: {type: query, inputs: {data: orders}, outputs: {data: totals}, ops: [{select: [spend]}]}
`;
  const files = { [FILE]: flow };

  test("a column is replaced on both sides, and a dataset of the same name stays", () => {
    const after = editsApply(files, columnEdits(graphDerive(files), "spend", "paid"));
    expect(parsed(after).datasets!.totals).toEqual({
      checks: [
        { statistic: { column: "paid", name: "min", min: 0, warn: { min: 5 } } },
        { usual: { name: "sum", column: "paid" } },
        { exists_in: { dataset: "spend", columns: { paid: "paid" } }, tolerance: { share: 0.1 } },
      ],
    });
  });

  test("a rename that is carried on leaves the other dataset alone", () => {
    const { edits } = columnCarry(graphDerive(files), "orders", "spend", "paid", { schemas: {}, ops: {} });
    const checks = (parsed(editsApply(files, edits)).datasets!.totals as unknown as { checks: unknown[] }).checks;
    expect(checks[2]).toEqual({
      exists_in: { dataset: "spend", columns: { paid: "spend" } },
      tolerance: { share: 0.1 },
    });
  });
});

describe("two checks", () => {
  const schema = (...names: string[]) => Object.fromEntries(names.map((name) => [name, "Int64"]));

  test("show a new name once, where it starts", () => {
    const before = { a: schema("id", "spend"), b: schema("spend"), c: schema("x") };
    const after = { a: schema("id", "paid"), b: schema("paid"), c: schema("x", "y") };
    expect(renamesFind(before, after, ["a", "b", "c"])).toEqual([{ dataset: "a", from: "spend", to: "paid" }]);
    expect(renamesFind(before, { a: { id: "Int64", paid: "String" } }, ["a"])).toEqual([]);
  });

  test("and a third one goes on from there", () => {
    const first = { dataset: "a", from: "spend", to: "pa" };
    const second = renamesMerge([first], [{ dataset: "a", from: "pa", to: "paid" }]);
    expect(second).toEqual([{ dataset: "a", from: "spend", to: "paid" }]);
    expect(renamesMerge(second, [{ dataset: "a", from: "paid", to: "spend" }])).toEqual([]);
  });
});
