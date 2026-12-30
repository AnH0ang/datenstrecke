/** Flow tests that the assistant drafts: from the rows of the model to files, and to what the person reads. */
import type { FlowNode, FlowTest } from "@/entities/flow";
import { textOf } from "@/shared/lib/text";

type Row = Record<string, unknown>;
type Rows = Record<string, Row[]>;
/** A test as the model gives it. */
export type Given = { name: string; protects: string; inputs: Rows; expect: Rows };

/** The rows of one port, as they would stand in the repository. */
export type Fixture = {
  port: string;
  expected: boolean;
  /** Below `tests/`. */
  path: string;
  content: string;
  columns: string[];
  /** Every cell as text. Null is a cell without a value. */
  rows: (string | null)[][];
};
export type TestDraft = {
  test: FlowTest;
  /** What would go wrong without it, in the words of the model. */
  protects: string;
  fixtures: Fixture[];
  /** What the run of the test said. The engine compares the rows, and not the model. */
  passed: boolean;
  message: string;
};

/** A person reads every row before it is saved. */
const MOST_ROWS = 20;
type Schemas = Record<string, Record<string, string>>;

/** What does not fit the transform, in words that a model can act on. */
export function testProblems(node: FlowNode, schemas: Schemas, { name, inputs, expect }: Given): string[] {
  const read = Object.fromEntries(node.inputs.map((slot) => [slot.port, schemas[slot.data ?? ""] ?? {}]));
  const written = Object.fromEntries(node.outputs.map((slot) => [slot.port, schemas[slot.data ?? ""] ?? {}]));
  const listed = (side: object) => Object.keys(side).join(", ");
  const found = [
    ...Object.keys(read).flatMap((port) => (inputs[port]?.length ? [] : [`the input ${port} has no rows`])),
    ...(Object.keys(expect).length ? [] : [`it expects nothing. The outputs are ${listed(written)}`]),
  ];
  const sides = [
    [inputs, read],
    [expect, written],
  ] as const;
  for (const [given, known] of sides) {
    for (const [port, rows] of Object.entries(given)) {
      const columns = known[port];
      if (!columns) found.push(`there is no port ${port}, only ${listed(known)}`);
      else if (rows.length > MOST_ROWS)
        found.push(`${port} has ${rows.length} rows, and at most ${MOST_ROWS} can be read`);
      else if (given === expect && !rows.length) found.push(`${port} expects no rows. Give rows that have to come out`);
      else {
        const unknown = columnsOf(rows).filter((column) => Object.keys(columns).length && !(column in columns));
        if (unknown.length) found.push(`${port} has no column ${unknown.join(", ")}. It has ${listed(columns)}`);
      }
    }
  }
  return found.map((text) => `${name}: ${text}`);
}

const columnsOf = (rows: Row[]) => [...new Set(rows.flatMap((row) => Object.keys(row)))];

/** The columns of the inputs that a test leaves out. A transform that names one of them cannot run. */
export const columnsLeftOut = (node: FlowNode, schemas: Schemas, { inputs }: Given): string[] =>
  node.inputs.flatMap(({ port, data }) =>
    Object.keys(schemas[data ?? ""] ?? {}).filter((column) => !columnsOf(inputs[port] ?? []).includes(column)),
  );

const isNested = (value: unknown) => typeof value === "object" && value !== null;
const cellOf = (value: unknown) =>
  value === null || value === undefined ? null : isNested(value) ? JSON.stringify(value) : textOf(value);
/** A text that a CSV file would turn into a number, such as the postcode 01067. */
const isNumeral = (value: unknown) => typeof value === "string" && /^\s*[-+]?[\d.]+(e[-+]?\d+)?\s*$/i.test(value);

const quoted = (cell: string | null) =>
  cell === null ? "" : cell === "" || /[",\r\n]|^\s|\s$/.test(cell) ? `"${cell.replaceAll('"', '""')}"` : cell;

/** CSV is the easiest to read in a diff. It holds no lists, and no text that looks like a number. */
function fixtureOf(port: string, expected: boolean, stem: string, rows: Row[]): Fixture {
  const columns = columnsOf(rows);
  const asJson = rows.some((row) => Object.values(row).some((value) => isNested(value) || isNumeral(value)));
  const cells = rows.map((row) => columns.map((column) => cellOf(row[column])));
  const lines = asJson
    ? `[\n${rows.map((row) => `  ${JSON.stringify(Object.fromEntries(columns.map((name) => [name, row[name] ?? null])))}`).join(",\n")}\n]\n`
    : `${[columns, ...cells].map((row) => row.map(quoted).join(",")).join("\n")}\n`;
  return { port, expected, path: `fixtures/${stem}.${asJson ? "json" : "csv"}`, content: lines, columns, rows: cells };
}

/** A name that makes a good file name, and that neither a test nor a fixture has yet. */
function nameOf(wanted: string, taken: Set<string>, paths: string[]): string {
  const plain =
    wanted
      .toLowerCase()
      .replaceAll(/[^a-z0-9]+/g, "_")
      .replaceAll(/^_+|_+$/g, "")
      .slice(0, 60) || "test";
  const isTaken = (name: string) => taken.has(name) || paths.some((path) => path.startsWith(`tests/fixtures/${name}_`));
  let name = plain;
  for (let number = 2; isTaken(name); number += 1) name = `${plain}_${number}`;
  taken.add(name);
  return name;
}

/** The drafts as they would be saved. `names` are the tests that are there, and `paths` the files of the branch. */
export function testsDrafted(
  transform: string,
  given: Given[],
  { names, paths }: { names: string[]; paths: string[] },
): Omit<TestDraft, "passed" | "message">[] {
  const taken = new Set(names);
  return given.map(({ name: wanted, protects, inputs, expect }) => {
    const name = nameOf(wanted, taken, paths);
    const ends = Object.keys(expect);
    const before = Object.entries(inputs).map(([port, rows]) => fixtureOf(port, false, `${name}_${port}`, rows));
    const after = ends.map((port) =>
      fixtureOf(port, true, ends.length > 1 ? `${name}_expected_${port}` : `${name}_expected`, expect[port] ?? []),
    );
    const byPort = (fixtures: Fixture[]) => Object.fromEntries(fixtures.map(({ port, path }) => [port, path]));
    const test = { name, transform, inputs: byPort(before), expect: byPort(after) };
    return { test, protects, fixtures: [...before, ...after] };
  });
}

/** The new files below `tests/`, by path. */
export const fixtureFiles = (drafts: Pick<TestDraft, "fixtures">[]): Record<string, string> =>
  Object.fromEntries(drafts.flatMap(({ fixtures }) => fixtures.map(({ path, content }) => [`tests/${path}`, content])));
