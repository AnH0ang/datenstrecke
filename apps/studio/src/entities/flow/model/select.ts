/** What a SQL statement makes of the columns of its tables. */
import { RESERVED, type Token, tokensOf } from "./sql";

/** `same` is the column itself, under its own or another name. `made` is a new one that is computed from it. */
export type Trace = "same" | "made";
/** The columns of a table that hold something of the one that is followed. */
export type Tracked = Map<string, Trace>;
/** A table of a statement. `columns` are all of them in their order, as far as they are known. */
export type Source = { tracked: Tracked; columns: string[] | null };

type Tables = Map<string, Source>;

const is = (token: Token | undefined, ...words: string[]) =>
  token !== undefined && !token.text.startsWith('"') && words.includes(token.text.toUpperCase());
/** What ends the tables of a SELECT. */
const ENDS = ["WHERE", "GROUP", "HAVING", "ORDER", "LIMIT", "OFFSET", "WINDOW", "QUALIFY"];
const COMBINED = ["UNION", "INTERSECT", "EXCEPT"];

/**
 * The columns of the result that come from the followed ones, or null for a statement that is not understood here.
 * Then nothing is said about it, because a guess would be worse.
 */
export function sqlFollow(sql: string, tables: Tables): Tracked | null {
  const words = tokensOf(sql).filter((token) => !/^(\s|--|\/\*)/.test(token.text));
  if (words.at(-1)?.text === ";") words.pop();
  return statement(words, tables)?.tracked ?? null;
}

/** The place of the bracket that closes the one at `from`. */
function closing(words: Token[], from: number): number {
  let depth = 0;
  for (let at = from; at < words.length; at += 1) {
    if (words[at]?.text === "(") depth += 1;
    if (words[at]?.text === ")") depth -= 1;
    if (depth === 0) return at;
  }
  return words.length;
}

/** The first place from `from` on that fits and lies outside of brackets, or the end. */
function outside(words: Token[], from: number, fits: (token: Token) => boolean): number {
  let at = from;
  while (at < words.length && !fits(words[at]!)) at = words[at]?.text === "(" ? closing(words, at) + 1 : at + 1;
  return Math.min(at, words.length);
}

function statement(words: Token[], tables: Tables): Source | null {
  const known = new Map(tables);
  let rest = words;
  if (is(rest[0], "WITH")) {
    let at = 1;
    for (;;) {
      const name = rest[at]?.name;
      const end = closing(rest, at + 2);
      const found = name && is(rest[at + 1], "AS") ? statement(rest.slice(at + 3, end), known) : null;
      if (!name || !found) return null;
      known.set(name, found);
      at = end + 1;
      if (rest[at]?.text !== ",") break;
      at += 1;
    }
    rest = rest.slice(at);
  }
  const end = outside(rest, 0, (token) => is(token, ...COMBINED));
  const first = select(rest.slice(0, end), known);
  if (!first || end === rest.length) return first;
  if (!is(rest[end], "UNION")) return first;
  // The rows of a union go below each other by the order of their columns, and the first part gives the names.
  const start = is(rest[end + 1], "ALL", "DISTINCT") ? end + 2 : end + 1;
  const second = statement(rest.slice(start), known);
  if (!second || !first.columns || !second.columns) return null;
  const tracked = new Map(first.tracked);
  first.columns.forEach((name, index) => {
    const trace = second.tracked.get(second.columns![index] ?? "");
    if (trace && tracked.get(name) !== "same") tracked.set(name, trace);
  });
  return { tracked, columns: first.columns };
}

function select(words: Token[], known: Tables): Source | null {
  if (!is(words[0], "SELECT")) return null;
  const from = outside(words, 1, (token) => is(token, "FROM"));
  const tables = sources(
    words.slice(
      from + 1,
      outside(words, from, (token) => is(token, ...ENDS)),
    ),
    known,
  );
  if (!tables) return null;
  const tracked: Tracked = new Map();
  let columns: string[] | null = [];
  const seen = new Set<string>();
  const add = (name: string, trace: Trace | null) => {
    columns?.push(name);
    if (trace && tracked.get(name) !== "same") tracked.set(name, trace);
  };
  let start = is(words[1], "DISTINCT", "ALL") ? 2 : 1;
  while (start < from) {
    const end = Math.min(
      outside(words, start, (token) => token.text === ","),
      from,
    );
    const item = words.slice(start, end);
    start = end + 1;
    if (item.at(-1)?.text === "*" && (item.length === 1 || item.at(-2)?.text === ".")) {
      const only = item.length > 1 ? item.at(-3)?.name : null;
      for (const [table, source] of tables) {
        if (only && table !== only) continue;
        if (!source.columns) columns = null;
        for (const name of source.columns ?? source.tracked.keys()) {
          // Polars adds the name of the table to a column that an earlier one has as well.
          add(seen.has(name) ? `${name}:${table}` : name, source.tracked.get(name) ?? null);
          seen.add(name);
        }
      }
      continue;
    }
    // Something like `* EXCLUDE (a)`.
    if (item[0]?.text === "*" || (item[1]?.text === "." && item[2]?.text === "*")) return null;
    const { expression, name } = named(item);
    const found = expressionTrace(expression, tables, known);
    if (found === undefined) return null;
    add(name, found);
  }
  return { tracked, columns };
}

/** An expression of the select list without its new name. Without one, it is called after its first column. */
function named(item: Token[]): { expression: Token[]; name: string } {
  const [before, last] = [item.at(-2), item.at(-1)];
  if (last?.name && is(before, "AS")) return { expression: item.slice(0, -2), name: last.name };
  const word = (token: Token | undefined) => Boolean(token?.name) && !RESERVED.has(token!.text.toUpperCase());
  const ends = word(before) || before?.text === ")" || is(before, "END") || /^['\d]/.test(before?.text ?? "");
  if (last?.name && word(last) && ends) return { expression: item.slice(0, -1), name: last.name };
  const first = item.find((token, at) => word(token) && ![".", "("].includes(item[at + 1]?.text ?? ""));
  return { expression: item, name: first?.name ?? "literal" };
}

/** The tables behind FROM and JOIN, by the name that columns use for them. */
function sources(words: Token[], known: Tables): Tables | null {
  const found: Tables = new Map();
  let at = 0;
  while (at < words.length) {
    const word = words[at];
    let source: Source | null;
    let name = word?.name ?? "";
    if (word?.text === "(") {
      const end = closing(words, at);
      source = statement(words.slice(at + 1, end), known);
      at = end + 1;
    } else {
      source = known.get(name) ?? null;
      at += 1;
    }
    if (!source || words[at]?.text === "(") return null;
    if (is(words[at], "AS")) at += 1;
    const alias = words[at]?.name;
    if (alias && !RESERVED.has(words[at]!.text.toUpperCase())) name = alias;
    found.set(name, source);
    at = outside(words, at, (token) => token.text === "," || is(token, "JOIN")) + 1;
  }
  return found;
}

/** How an expression comes from the followed columns. Null if it does not, and undefined if that is not known. */
function expressionTrace(words: Token[], tables: Tables, known: Tables): Trace | null | undefined {
  const alone =
    words.length === 1 || (words.length === 3 && words[1]?.text === "." && tables.has(words[0]?.name ?? ""));
  let found: Trace | null = null;
  for (let at = 0; at < words.length; at += 1) {
    const [before, word, after] = [words[at - 1], words[at]!, words[at + 1]];
    if (word.text === "(" && is(after, "SELECT", "WITH")) {
      const end = closing(words, at);
      const inner = statement(words.slice(at + 1, end), new Map([...known, ...tables]));
      if (!inner) return undefined;
      if (inner.tracked.size) found = "made";
      at = end;
      continue;
    }
    if (word.name === null || (after?.text === "(" && !word.text.startsWith('"'))) continue;
    // What follows AS inside of an expression is a type.
    if (is(before, "AS")) continue;
    if (after?.text === "." && tables.has(word.name)) continue;
    const table = before?.text === "." ? words[at - 2]?.name : undefined;
    // A name behind another dot is a field of a struct.
    if (before?.text === "." && !(table && tables.has(table))) continue;
    const owner = table ? tables.get(table) : [...tables.values()].find((source) => source.tracked.has(word.name!));
    const trace = owner?.tracked.get(word.name);
    if (trace) found = alone ? trace : "made";
  }
  return found;
}
