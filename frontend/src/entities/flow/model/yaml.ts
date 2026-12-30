/** Small edits of YAML text. What an edit does not touch keeps its style, its comments and its spacing. */
import { type Document, isMap, isNode, isScalar, isSeq, type Pair, parseDocument } from "yaml";

export type Path = (string | number)[];

const STYLE = { lineWidth: 0, indentSeq: true, flowCollectionPadding: false } as const;

/** The text after an edit of its document, or null when the text is no valid YAML. */
export function textEdit(text: string, edit: (document: Document) => void): string | null {
  const document = parseDocument(text, { version: "1.2" });
  if (document.errors.length) return null;
  const before = document.toString(STYLE);
  edit(document);
  const after = document.toString(STYLE);
  const kept = linesKeep(text, before, after);
  // A file with another indentation cannot take single lines in this one, so it is written anew.
  return meaning(kept) === meaning(after) ? kept : after;
}

function meaning(text: string): string {
  const document = parseDocument(text, { version: "1.2" });
  return document.errors.length ? "" : JSON.stringify(document.toJS());
}

export function textWrite(value: unknown): string {
  const document = parseDocument("");
  document.contents = document.createNode(value) as never;
  return document.toString(STYLE);
}

/** Pairs of equal lines in order, as many as possible. */
function linesAlign(left: string[], right: string[]): [number, number][] {
  const pairs: [number, number][] = [];
  let start = 0;
  while (start < left.length && start < right.length && left[start] === right[start]) pairs.push([start, start++]);
  const tail: [number, number][] = [];
  let [rows, columns] = [left.length - start, right.length - start];
  while (rows > 0 && columns > 0 && left[start + rows - 1] === right[start + columns - 1])
    tail.unshift([start + --rows, start + --columns]);
  // The longest common sequence of the part in between.
  const common = Array.from({ length: rows + 1 }, () => Array.from({ length: columns + 1 }, () => 0));
  const at = (row: number, column: number) => common[row]?.[column] ?? 0;
  for (let row = rows - 1; row >= 0; row -= 1) {
    for (let column = columns - 1; column >= 0; column -= 1) {
      const same = left[start + row] === right[start + column];
      (common[row] as number[])[column] = same
        ? at(row + 1, column + 1) + 1
        : Math.max(at(row + 1, column), at(row, column + 1));
    }
  }
  for (let row = 0, column = 0; row < rows && column < columns;) {
    if (left[start + row] === right[start + column]) pairs.push([start + row++, start + column++]);
    else if (at(row + 1, column) >= at(row, column + 1)) row += 1;
    else column += 1;
  }
  return [...pairs, ...tail];
}

/**
 * Writing a document normalises spaces, also in lines that nobody edited.
 * So the difference between the written text before and after the edit is applied to the original text.
 */
function linesKeep(original: string, before: string, after: string): string {
  if (original === before) return after;
  const [own, old, now] = [original.split("\n"), before.split("\n"), after.split("\n")];
  const bare = (lines: string[]) => lines.map((line) => line.replaceAll(/\s/g, ""));
  const place = new Map(linesAlign(bare(old), bare(own)));
  const result: string[] = [];
  let [read, copied, written] = [0, 0, 0];
  // Lines that are the same before and after, and that the original text has as well, are fixed points.
  for (const [line, target] of [
    ...linesAlign(old, now).filter(([line]) => place.has(line)),
    [old.length, now.length] as [number, number],
  ]) {
    const here = place.get(line) ?? own.length;
    const [gone, come] = [old.slice(read, line), now.slice(written, target)];
    result.push(...(gone.join("\n") === come.join("\n") ? own.slice(copied, here) : come));
    if (line < old.length) result.push(own[here] ?? "");
    [read, copied, written] = [line + 1, here + 1, target + 1];
  }
  return result.join("\n");
}

const plain = (value: unknown) => typeof value !== "object" || value === null;
const isRecord = (value: unknown): value is Record<string, unknown> => !plain(value) && !Array.isArray(value);

export const keyOf = (pair: Pair) => String(isScalar(pair.key) ? pair.key.value : pair.key);

/** Clusters are named by their number, which stands there without quotes. */
const keyCreate = (key: string, path: Path) => (path.at(-1) === "names" && /^\d+$/.test(key) ? Number(key) : key);

/** A new value. A short list or mapping of plain values reads best on one line. */
export function valueCreate(document: Document, value: unknown, path: Path): unknown {
  const node = document.createNode(value);
  const key = String(path.at(-1) ?? "");
  if (isMap(node)) for (const pair of node.items) pair.key = document.createNode(keyCreate(keyOf(pair), path));
  // A typed table: its columns on one line, and a line for each row. A trigger or a rule: a line for each field.
  const listed = path[0] === "triggers" || path[0] === "notify";
  if ((key === "values" || listed) && isMap(node) && isRecord(value))
    for (const pair of node.items) pair.value = valueCreate(document, value[keyOf(pair)], [...path, keyOf(pair)]);
  if (listed && isSeq(node) && Array.isArray(value) && !value.every(plain))
    node.items = value.map((item, index) => valueCreate(document, item, [...path, index]));
  const short = JSON.stringify(value)?.length < 80;
  if (isSeq(node) && Array.isArray(value) && value.length && value.every(plain) && short && key !== "sort")
    node.flow = true;
  if (isSeq(node) && Array.isArray(value) && value.some(Array.isArray))
    for (const item of node.items) if (isSeq(item)) item.flow = true;
  if (
    isMap(node) &&
    isRecord(value) &&
    Object.values(value).every(plain) &&
    short &&
    ["params", "into", "options", "validation", "join", "inputs", "outputs", "types"].includes(key)
  )
    node.flow = true;
  return node;
}

/** Writes a value over what is there. Equal parts of lists and mappings keep their nodes. */
export function valueMerge(document: Document, before: unknown, value: unknown, path: Path): unknown {
  if (isScalar(before) && plain(value)) {
    if (before.value === value) return before;
    before.value = value;
    // A text that needs quotes gets them again.
    delete before.source;
    if (typeof value === "string") delete before.type;
    return before;
  }
  if (isMap(before) && isRecord(value)) {
    const pairs = new Map(before.items.map((pair) => [keyOf(pair), pair]));
    before.items = Object.entries(value)
      .filter(([, inner]) => inner !== undefined)
      .map(([key, inner]) => {
        const pair = pairs.get(key);
        if (!pair) return document.createPair(keyCreate(key, path), valueCreate(document, inner, [...path, key]));
        pair.value = valueMerge(document, pair.value, inner, [...path, key]);
        return pair;
      });
    return before;
  }
  if (isSeq(before) && Array.isArray(value)) {
    const old = before.items.map((item) => JSON.stringify(isNode(item) ? item.toJS(document) : item));
    const free = new Set(old.keys());
    const take = (index: number) => {
      free.delete(index);
      return before.items[index];
    };
    // Equal items first, wherever they moved. Then a changed item takes the place it had.
    const same = value.map((item) => {
      const index = [...free].find((place) => old[place] === JSON.stringify(item));
      return index === undefined ? undefined : take(index);
    });
    before.items = value.map((item, index) => {
      if (same[index] !== undefined) return same[index];
      const alike =
        free.has(index) && isMap(before.items[index]) === isRecord(item) && shared(before.items[index], item);
      return alike
        ? valueMerge(document, take(index), item, [...path, index])
        : valueCreate(document, item, [...path, index]);
    });
    return before;
  }
  return valueCreate(document, value, path);
}

/** Two steps of a query are the same step only when they have a key in common. */
const shared = (before: unknown, value: unknown) =>
  !isMap(before) || !isRecord(value) || before.items.some((pair) => keyOf(pair) in value);
