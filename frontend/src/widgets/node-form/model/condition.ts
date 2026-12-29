import { t } from "@lingui/core/macro";

/**
 * Conditions as rows of column, operator and value, and as groups of such rows. They are read from Polars SQL and
 * written back as such.
 */

export type ValueKind = "text" | "number" | "boolean" | "date" | "time" | "variable" | "column" | "unit";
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
  | "last"
  | "this"
  | "empty"
  | "filled";
export type Term = { column: string; operator: Operator; values: Operand[] };
/** Rows of which all must be true, or one. A row can be a group of its own. */
export type Condition = { join: "AND" | "OR"; terms: (Term | Condition)[] };

export const isGroup = (row: Term | Condition): row is Condition => "terms" in row;

/** What relative dates count in. They count back from the date of the run, so that a build can be repeated. */
export const UNITS = ["day", "week", "month", "quarter", "year"];
const TODAY = "${run.date}";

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

type Takes = "none" | "one" | "two" | "many" | "span" | "unit";
const TAKES: Partial<Record<Operator, Takes>> = {
  empty: "none",
  filled: "none",
  between: "two",
  in: "many",
  not_in: "many",
  last: "span",
  this: "unit",
};
/** Which values an operator takes. A span is a number and its unit. */
export const takes = (operator: Operator): Takes => TAKES[operator] ?? "one";

type Token = { type: "word" | "name" | "text" | "number" | "variable" | "sign"; text: string };

const TOKEN =
  /\s*(?:'((?:[^']|'')*)'|"((?:[^"]|"")*)"|(\$\{\s*[\w.]+\s*\})|(-?\d+(?:\.\d+)?)(?![\w.])|([A-Za-z_]\w*)|(<=|>=|<>|!=|[=<>(),-]))/y;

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

  /** Rows with OR between them. AND binds closer, so each of them can be a group without brackets. */
  any(): Term | Condition {
    return this.rows("OR", () => this.rows("AND", () => this.row()));
  }

  rows(join: Condition["join"], read: () => Term | Condition): Term | Condition {
    const terms = [read()];
    while (this.next("word", join)) terms.push(read());
    return terms.length > 1 ? { join, terms } : (terms[0] as Term | Condition);
  }

  row(): Term | Condition {
    if (!this.next("sign", "(")) return this.term();
    const inner = this.any();
    this.need("sign", ")");
    return inner;
  }

  /** The day of a column, as relative dates compare it. */
  day(): string {
    this.need("word", "CAST");
    this.need("sign", "(");
    const column = this.need("name");
    this.need("word", "AS");
    this.need("word", "DATE");
    this.need("sign", ")");
    return column;
  }

  /** `CAST(ts AS DATE) > ${run.date} - INTERVAL '3 months' AND CAST(ts AS DATE) <= ${run.date}` */
  last(): Term {
    const column = this.day();
    this.need("sign", ">");
    this.need("variable", TODAY.toUpperCase());
    this.need("sign", "-");
    this.need("word", "INTERVAL");
    const [, number = "", unit = ""] = /^(\d+) (\w+?)s?$/.exec(this.need("text")) ?? [];
    this.need("word", "AND");
    const same = this.day() === column;
    this.need("sign", "<=");
    this.need("variable", TODAY.toUpperCase());
    if (!same || !UNITS.includes(unit)) throw new SyntaxError("not a simple condition");
    return {
      column,
      operator: "last",
      values: [
        { kind: "number", text: number },
        { kind: "unit", text: unit },
      ],
    };
  }

  /** `DATEDIFF('year', ts, ${run.date}) = 0`, after its first bracket. */
  current(): Term {
    const unit = this.need("text");
    this.need("sign", ",");
    const column = this.need("name");
    this.need("sign", ",");
    this.need("variable", TODAY.toUpperCase());
    this.need("sign", ")");
    this.need("sign", "=");
    this.need("number", "0");
    if (!UNITS.includes(unit)) throw new SyntaxError("not a simple condition");
    return { column, operator: "this", values: [{ kind: "unit", text: unit }] };
  }

  term(): Term {
    if (this.next("word", "NOT"))
      return { column: this.need("name"), operator: "eq", values: [{ kind: "boolean", text: "false" }] };
    const { type, text } = this.tokens[this.at] ?? {};
    if (type === "word" && text === "CAST") return this.last();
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
    if (name === "DATEDIFF") return this.current();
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
    const row = reader.any();
    if (reader.at !== found.length) return null;
    return isGroup(row) ? row : { join: "AND", terms: [row] };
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
    case "last": {
      const [number = "", unit = ""] = values.map((item) => item.text);
      const back = `INTERVAL '${number} ${unit}${number === "1" ? "" : "s"}'`;
      return `CAST(${name} AS DATE) > ${TODAY} - ${back} AND CAST(${name} AS DATE) <= ${TODAY}`;
    }
    case "this":
      return `DATEDIFF('${values[0]?.text}', ${name}, ${TODAY}) = 0`;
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
  const wanted = { none: 0, one: 1, two: 2, many: 1, span: 2, unit: 1 }[takes(operator)];
  if (operator === "last" && !/^[1-9]\d*$/.test(values[0]?.text ?? "")) return false;
  return column !== "" && values.length >= wanted && values.every((item) => item.kind === "text" || item.text !== "");
}

/** Set one of two values. The other one can still be missing, and then the row is not finished. */
export const valuesPut = (values: Operand[], at: number, value: Operand): Operand[] =>
  Array.from({ length: Math.max(values.length, at + 1) }, (_, index) =>
    index === at ? value : (values[index] ?? { kind: "number", text: "" }),
  );

/** The condition as SQL. A row that is not finished yet is left out, and a group without any other one as well. */
export function conditionWrite({ join, terms }: Condition): string {
  const written = terms.map((row) => {
    if (!isGroup(row)) return isComplete(row) ? termWrite(row) : "";
    return finished(row) > 1 ? `(${conditionWrite(row)})` : conditionWrite(row);
  });
  return written.filter(Boolean).join(` ${join} `);
}

/** How many rows of a group say something. */
const finished = (group: Condition): number =>
  group.terms.filter((row) => (isGroup(row) ? finished(row) > 0 : isComplete(row))).length;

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
  const ranges: Operator[] = [...ANY, "gt", "ge", "lt", "le", "between"];
  if (type.startsWith("Date")) return [...ranges, "last", "this", ...NULLS];
  if (/^(U?Int|Float|Decimal|Time)/.test(type)) return [...ranges, ...NULLS];
  if (/^(List|Struct|Array)/.test(type)) return NULLS;
  const texts: Operator[] = [...ANY, "contains", "not_contains", "starts", "ends", "matches", ...NULLS];
  return type === "" ? [...texts, "gt", "ge", "lt", "le", "between", "last", "this"] : texts;
}

/** An operator in words. Times are before and after, and numbers less and greater. */
export function operatorLabel(operator: Operator, type: string): string {
  const time = /^(Date|Time)/.test(type);
  const labels: Record<Operator, string> = {
    eq: t`is`,
    ne: t`is not`,
    // Beside a missing value, nothing is unequal. This one keeps such rows.
    differs: t`is not, or is empty`,
    in: t`is one of`,
    not_in: t`is none of`,
    gt: time ? t`is after` : t`is greater than`,
    ge: time ? t`is on or after` : t`is at least`,
    lt: time ? t`is before` : t`is less than`,
    le: time ? t`is on or before` : t`is at most`,
    between: t`is between`,
    contains: t`contains`,
    not_contains: t`does not contain`,
    starts: t`starts with`,
    ends: t`ends with`,
    matches: t`matches the pattern`,
    last: t`is in the last`,
    this: t`is in this`,
    empty: t`is empty`,
    filled: t`is not empty`,
  };
  return labels[operator];
}
