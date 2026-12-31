/** Column names inside Polars SQL. Texts, comments and `${…}` are left alone. */

const TOKENS =
  /'(?:[^']|'')*'|"(?:[^"]|"")*"|\$\{[^}]*\}|--[^\n]*|\/\*[\s\S]*?\*\/|[\p{L}_][\p{L}\p{N}_$]*|\d[\w.]*|\s+|[^\s]/gu;
const WORD = /^[\p{L}_]/u;
export const RESERVED = new Set(
  (
    "ALL AND ANY AS ASC BETWEEN BY CASE CAST CROSS DESC DISTINCT ELSE END EXCEPT EXISTS FALSE FROM FULL GROUP HAVING " +
    "IN INNER INTERSECT INTO IS JOIN LEFT LIKE LIMIT NOT NULL OFFSET ON OR ORDER OUTER OVER PARTITION RIGHT SELECT " +
    "SEMI ANTI TABLE THEN TRUE UNION USING VALUES WHEN WHERE WITH"
  ).split(" "),
);

/** A column as SQL has to write it. */
export const sqlName = (name: string) =>
  /^[A-Za-z_]\w*$/.test(name) && !RESERVED.has(name.toUpperCase()) ? name : `"${name.replaceAll('"', '""')}"`;

export type Token = { text: string; name: string | null };

export const tokensOf = (sql: string): Token[] =>
  (sql.match(TOKENS) ?? []).map((text) => ({
    text,
    name: text.startsWith('"') ? text.slice(1, -1).replaceAll('""', '"') : WORD.test(text) ? text : null,
  }));

type Options = {
  /** Whether a name after AS is one of the columns too, or a new column that only has the same name. */
  aliases?: boolean;
  /** Whether a column belongs to the renamed table, by what stands before its dot. Empty is a name without one. */
  owner?: (table: string) => boolean;
};

type Word = {
  token: Token;
  before: Token | undefined;
  after: Token | undefined;
  type: boolean;
  table: string;
  last: boolean;
};

/** The tokens that mean something, each with its neighbours. */
function wordsOf(tokens: Token[]): Word[] {
  const solid = tokens.filter((token) => !/^(\s|--|\/\*)/.test(token.text));
  const opened: boolean[] = [];
  let last = false;
  return solid.map((token, place) => {
    const [before, after] = [solid[place - 1], solid[place + 1]];
    if (token.text === "(") opened.push(/^(TRY_)?CAST$/i.test(before?.text ?? ""));
    if (token.text === ")") opened.pop();
    if (!opened.length && /^ORDER$/i.test(token.text)) last = true;
    return {
      token,
      before,
      after,
      last,
      // What follows AS inside a CAST is a type.
      type: Boolean(opened.at(-1)) && isAs(before),
      table: before?.text === "." ? (solid[place - 2]?.name ?? "") : "",
    };
  });
}

const isAs = (token: Token | undefined) => token?.text.toUpperCase() === "AS";

/** Every name in a statement: tables, columns, functions and words of the language. */
export const sqlNames = (sql: string): Set<string> =>
  new Set(tokensOf(sql).flatMap(({ name }) => (name === null ? [] : [name])));

/** The names that a statement gives to its results. */
export const sqlAliases = (sql: string): Set<string> =>
  new Set(
    wordsOf(tokensOf(sql)).flatMap(({ token, before, type }) =>
      isAs(before) && !type && token.name ? [token.name] : [],
    ),
  );

/** An expression or a statement with other names for some columns. */
export function sqlRename(sql: string, names: Map<string, string>, options: Options = {}): string {
  const { aliases = true, owner = () => true } = options;
  const tokens = tokensOf(sql);
  const made = aliases ? new Set<string>() : sqlAliases(sql);
  for (const { token, before, after, type, table, last } of wordsOf(tokens)) {
    const to = token.name === null ? undefined : names.get(token.name);
    if (to === undefined || type || !owner(table)) continue;
    const quoted = token.text.startsWith('"');
    // A table or a function has the same name.
    if (after?.text === "." || (after?.text === "(" && !quoted)) continue;
    // A new column that has the name, and the order of the result, which goes by the new columns.
    if (made.has(token.name!) && (isAs(before) || (last && !table))) continue;
    token.text = quoted ? `"${to.replaceAll('"', '""')}"` : sqlName(to);
  }
  return tokens.map((token) => token.text).join("");
}

/** How a statement calls one of its tables: by its name, and by the short name that it gives it. */
export function sqlTables(sql: string, table: string): Set<string> {
  const words = tokensOf(sql).filter((token) => !/^(\s|--|\/\*)/.test(token.text));
  const found = new Set([table]);
  words.forEach((word, index) => {
    const before = words[index - 1]?.text.toUpperCase() ?? "";
    if (word.name !== table || !["FROM", "JOIN", ","].includes(before)) return;
    const next = words[index + 1]?.text.toUpperCase() === "AS" ? words[index + 2] : words[index + 1];
    if (next?.name && !RESERVED.has(next.name.toUpperCase())) found.add(next.name);
  });
  return found;
}

/**
 * Whether a statement hands a column on under its own name: its select list names it, or takes everything with a
 * star. `owner` says which table the column belongs to, as for a new name.
 */
export function sqlPasses(sql: string, name: string, owner: (table: string) => boolean): boolean {
  if (sqlAliases(sql).has(name)) return false;
  let [depth, inside] = [0, false];
  const list = wordsOf(tokensOf(sql)).filter(({ token, last }) => {
    if (token.text === "(") depth += 1;
    if (token.text === ")") depth -= 1;
    // A common table is in brackets, so the first list outside of them is the one of the result.
    if (depth === 0 && !last && /^SELECT$/i.test(token.text)) inside = true;
    if (depth === 0 && /^FROM$/i.test(token.text)) inside = false;
    return inside;
  });
  return list.some(({ token, before, after, table }) => {
    if (token.name === name) return after?.text !== "." && after?.text !== "(" && owner(table);
    const all = token.text === "*" && /^(SELECT|DISTINCT|,|\.)$/i.test(before?.text ?? "");
    return all && owner(table);
  });
}
