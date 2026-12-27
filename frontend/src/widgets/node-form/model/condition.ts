/** Conditions as rows of column, operator and value. They are read from Polars SQL and written back as such. */

export type ValueKind = "text" | "number" | "boolean" | "date" | "time" | "variable" | "column";
export type Operand = { kind: ValueKind; text: string };
export type Operator =
  | "eq"
  | "ne"
  | "differs"
  | "gt"
  | "ge"
  | "lt"
  | "le"
  | "between"
  | "in"
  | "not_in"
  | "contains"
  | "not_contains"
  | "starts"
  | "ends"
  | "matches"
  | "empty"
  | "filled";
export type Term = { column: string; operator: Operator; values: Operand[] };
export type Condition = { join: "AND" | "OR"; terms: Term[] };

const COMPARED: Record<string, Operator> = {
  "=": "eq",
  "<>": "ne",
  "!=": "ne",
  ">": "gt",
  ">=": "ge",
  "<": "lt",
  "<=": "le",
};
const SIGNS: Partial<Record<Operator, string>> = { eq: "=", ne: "<>", gt: ">", ge: ">=", lt: "<", le: "<=" };
const CALLED: Record<string, Operator> = { STARTS_WITH: "starts", ENDS_WITH: "ends", REGEXP_LIKE: "matches" };
const CALLS: Partial<Record<Operator, string>> = { starts: "STARTS_WITH", ends: "ENDS_WITH", matches: "REGEXP_LIKE" };
const WORDS = new Set(
  "AND OR NOT IN IS NULL TRUE FALSE LIKE ILIKE BETWEEN CASE WHEN THEN ELSE END DATE CAST AS INTERVAL SELECT FROM WHERE".split(
    " ",
  ),
);

/** How many values an operator takes. */
export const takes = (operator: Operator): "none" | "one" | "two" | "many" =>
  operator === "empty" || operator === "filled"
    ? "none"
    : operator === "between"
      ? "two"
      : operator === "in" || operator === "not_in"
        ? "many"
        : "one";

type Token = { type: "word" | "name" | "text" | "number" | "variable" | "sign"; text: string };

const TOKEN =
  /\s*(?:'((?:[^']|'')*)'|"((?:[^"]|"")*)"|(\$\{\s*[\w.]+\s*\})|(-?\d+(?:\.\d+)?)(?![\w.])|([A-Za-z_]\w*)|(<=|>=|<>|!=|[=<>(),]))/y;

function tokens(sql: string): Token[] | null {
  const found: Token[] = [];
  const text = sql.trim();
  TOKEN.lastIndex = 0;
  while (TOKEN.lastIndex < text.length) {
    const match = TOKEN.exec(text);
    if (!match) return null;
    const [, quoted, named, variable, number, word, sign] = match;
    if (quoted !== undefined) found.push({ type: "text", text: quoted.replaceAll("''", "'") });
    else if (named !== undefined) found.push({ type: "name", text: named.replaceAll('""', '"') });
    else if (variable !== undefined) found.push({ type: "variable", text: variable.replaceAll(/\s/g, "") });
    else if (number !== undefined) found.push({ type: "number", text: number });
    else if (word !== undefined)
      found.push(
        WORDS.has(word.toUpperCase()) ? { type: "word", text: word.toUpperCase() } : { type: "name", text: word },
      );
    else if (sign !== undefined) found.push({ type: "sign", text: sign });
  }
  return found;
}

/** Reads one token after the other. Whatever does not fit makes the whole condition one that only text can show. */
class Reader {
  at = 0;
  constructor(readonly tokens: Token[]) {}

  next(type: Token["type"], text?: string): string | null {
    const token = this.tokens[this.at];
    if (!token || token.type !== type || (text !== undefined && token.text.toUpperCase() !== text)) return null;
    this.at += 1;
    return token.text;
  }

  need(type: Token["type"], text?: string): string {
    const found = this.next(type, text);
    if (found === null) throw new SyntaxError("not a simple condition");
    return found;
  }

  value(): Operand {
    const plain = (["text", "number", "variable"] as const).find((type) => this.tokens[this.at]?.type === type);
    if (plain) return { kind: plain, text: this.need(plain) };
    for (const word of ["TRUE", "FALSE"])
      if (this.next("word", word)) return { kind: "boolean", text: word.toLowerCase() };
    if (this.next("word", "DATE")) return { kind: "date", text: this.need("text") };
    if (this.next("word", "CAST")) {
      this.need("sign", "(");
      const text = this.need("text");
      this.need("word", "AS");
      this.need("name", "TIMESTAMP");
      this.need("sign", ")");
      return { kind: "time", text };
    }
    return { kind: "column", text: this.need("name") };
  }

  term(): Term {
    if (this.next("word", "NOT"))
      return { column: this.need("name"), operator: "eq", values: [{ kind: "boolean", text: "false" }] };
    const column = this.need("name");
    if (this.next("sign", "(")) return this.call(column.toUpperCase());
    const sign = this.tokens[this.at];
    if (sign?.type === "sign" && COMPARED[sign.text]) {
      this.at += 1;
      return { column, operator: COMPARED[sign.text] as Operator, values: [this.value()] };
    }
    if (this.next("word", "IS")) {
      if (this.next("name", "DISTINCT")) {
        this.need("word", "FROM");
        return { column, operator: "differs", values: [this.value()] };
      }
      const filled = this.next("word", "NOT") !== null;
      this.need("word", "NULL");
      return { column, operator: filled ? "filled" : "empty", values: [] };
    }
    const not = this.next("word", "NOT") !== null;
    if (this.next("word", "IN")) {
      this.need("sign", "(");
      const values = [this.value()];
      while (this.next("sign", ",")) values.push(this.value());
      this.need("sign", ")");
      return { column, operator: not ? "not_in" : "in", values };
    }
    if (!not && this.next("word", "BETWEEN")) {
      const low = this.value();
      this.need("word", "AND");
      return { column, operator: "between", values: [low, this.value()] };
    }
    if (this.next("word", "LIKE")) return this.like(column, not);
    if (not) throw new SyntaxError("not a simple condition");
    return { column, operator: "eq", values: [{ kind: "boolean", text: "true" }] };
  }

  call(name: string): Term {
    const column = this.need("name");
    this.need("sign", ",");
    const values = [this.value()];
    this.need("sign", ")");
    if (CALLED[name]) return { column, operator: CALLED[name], values };
    if (name !== "STRPOS") throw new SyntaxError("not a simple condition");
    const none = this.next("sign", "=") !== null;
    if (!none) this.need("sign", ">");
    this.need("number", "0");
    return { column, operator: none ? "not_contains" : "contains", values };
  }

  /** A LIKE whose only wildcards stand at its ends. */
  like(column: string, not: boolean): Term {
    const [, start, inner = "", end] = /^(%?)([^%_]*)(%?)$/.exec(this.need("text")) ?? [];
    const operator = start && end ? "contains" : end ? "starts" : start ? "ends" : null;
    if (!operator || (not && operator !== "contains")) throw new SyntaxError("not a simple condition");
    return { column, operator: not ? "not_contains" : operator, values: [{ kind: "text", text: inner }] };
  }
}

/** The rows of a condition, or null when it says more than rows can show. */
export function conditionRead(sql: string): Condition | null {
  const found = tokens(sql);
  if (!found) return null;
  if (found.length === 0) return { join: "AND", terms: [] };
  const reader = new Reader(found);
  try {
    const terms = [reader.term()];
    const join = reader.next("word", "OR") ? "OR" : reader.next("word", "AND") ? "AND" : null;
    if (join) {
      do terms.push(reader.term());
      while (reader.next("word", join));
    }
    return reader.at === found.length ? { join: join ?? "AND", terms } : null;
  } catch {
    return null;
  }
}

const quote = (text: string) => `'${text.replaceAll("'", "''")}'`;

/** The name of a column as SQL. */
export const columnWrite = (name: string) =>
  /^[a-z_]\w*$/i.test(name) && !WORDS.has(name.toUpperCase()) ? name : `"${name.replaceAll('"', '""')}"`;

function valueWrite({ kind, text }: Operand): string {
  switch (kind) {
    case "number":
    case "variable":
      return text;
    case "boolean":
      return text.toUpperCase();
    case "date":
      return `DATE ${quote(text)}`;
    case "time":
      return `CAST(${quote(text)} AS TIMESTAMP)`;
    case "column":
      return columnWrite(text);
    default:
      return quote(text);
  }
}

function termWrite({ column, operator, values }: Term): string {
  const name = columnWrite(column);
  const [first = "", second = ""] = values.map(valueWrite);
  switch (operator) {
    case "empty":
      return `${name} IS NULL`;
    case "filled":
      return `${name} IS NOT NULL`;
    case "differs":
      return `${name} IS DISTINCT FROM ${first}`;
    case "between":
      return `${name} BETWEEN ${first} AND ${second}`;
    case "in":
    case "not_in":
      return `${name} ${operator === "in" ? "IN" : "NOT IN"} (${values.map(valueWrite).join(", ")})`;
    case "contains":
    case "not_contains":
      return `STRPOS(${name}, ${first}) ${operator === "contains" ? "> 0" : "= 0"}`;
    default:
      return CALLS[operator] ? `${CALLS[operator]}(${name}, ${first})` : `${name} ${SIGNS[operator]} ${first}`;
  }
}

/** Whether a row says enough to be written. */
export function isComplete({ column, operator, values }: Term): boolean {
  const wanted = { none: 0, one: 1, two: 2, many: 1 }[takes(operator)];
  return column !== "" && values.length >= wanted && values.every((item) => item.kind === "text" || item.text !== "");
}

/** Set one of two values. The other one can still be missing, and then the row is not finished. */
export const valuesPut = (values: Operand[], at: number, value: Operand): Operand[] =>
  Array.from({ length: Math.max(values.length, at + 1) }, (_, index) =>
    index === at ? value : (values[index] ?? { kind: "number", text: "" }),
  );

/** The condition as SQL. A row that is not finished yet is left out. */
export const conditionWrite = ({ join, terms }: Condition): string =>
  terms.filter(isComplete).map(termWrite).join(` ${join} `);

const NUMBER = /^-?\d+(\.\d+)?$/;

/** What somebody typed or chose, as a value that can be compared with a column of this type. */
export function operandOf(text: string, type: string): Operand {
  if (/^\$\{[\w.]+\}$/.test(text)) return { kind: "variable", text };
  if (type === "Boolean") return { kind: "boolean", text };
  if (/^(U?Int|Float|Decimal)/.test(type) && NUMBER.test(text)) return { kind: "number", text };
  if (type.startsWith("Date") && /^\d{4}-\d\d-\d\d/.test(text))
    return { kind: text.length > 10 ? "time" : "date", text };
  // The type is not known, for example after a pivot that finds its own columns.
  if (type === "" && NUMBER.test(text)) return { kind: "number", text };
  return { kind: "text", text };
}

const ANY: Operator[] = ["eq", "ne", "differs", "in", "not_in"];
const NULLS: Operator[] = ["empty", "filled"];

/** The operators that make sense for a type of column, in the order of the menu. */
export function operatorsFor(type: string): Operator[] {
  if (type === "Boolean") return ["eq", ...NULLS];
  if (/^(U?Int|Float|Decimal|Date|Time)/.test(type)) return [...ANY, "gt", "ge", "lt", "le", "between", ...NULLS];
  if (/^(List|Struct|Array)/.test(type)) return NULLS;
  const texts: Operator[] = [...ANY, "contains", "not_contains", "starts", "ends", "matches", ...NULLS];
  return type === "" ? [...texts, "gt", "ge", "lt", "le", "between"] : texts;
}

/** An operator in words. Times are before and after, and numbers less and greater. */
export function operatorLabel(operator: Operator, type: string): string {
  const time = /^(Date|Time)/.test(type);
  const labels: Record<Operator, string> = {
    eq: "is",
    ne: "is not",
    // Beside a missing value, nothing is unequal. This one keeps such rows.
    differs: "is not, or is empty",
    in: "is one of",
    not_in: "is none of",
    gt: time ? "is after" : "is greater than",
    ge: time ? "is on or after" : "is at least",
    lt: time ? "is before" : "is less than",
    le: time ? "is on or before" : "is at most",
    between: "is between",
    contains: "contains",
    not_contains: "does not contain",
    starts: "starts with",
    ends: "ends with",
    matches: "matches the pattern",
    empty: "is empty",
    filled: "is not empty",
  };
  return labels[operator];
}
