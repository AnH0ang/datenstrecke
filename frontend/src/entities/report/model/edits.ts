import { isMap, isSeq } from "yaml";

import { textEdit, textWrite, valueCreate, valueMerge } from "@/entities/flow/@x/report";

import { type Report, type ReportItem, reportRead } from "./report";

/** The text of a new report. */
export const reportWrite = ({
  title,
  description,
  items,
}: {
  title: string;
  description?: string;
  items: ReportItem[];
}) => textWrite({ title, ...(description ? { description } : {}), items: items.map(itemWritten) });

/** The order in which people read an item. */
const FIRST = [
  "type",
  "title",
  "hide_title",
  "note",
  "dataset",
  "query",
  "filters",
  "kind",
  "x",
  "row",
  "y",
  "measure",
  "color",
];
/** How it is shown, which nobody has to know who asks what it shows. */
const LAST = ["width", "place"];

/** An item without its empty fields, with the important ones first. */
export function itemWritten(item: ReportItem): ReportItem {
  const between = Object.keys(item).filter((key) => !FIRST.includes(key) && !LAST.includes(key));
  const keys = [...FIRST, ...between, ...LAST];
  const empty = (value: unknown) =>
    value === undefined || value === "" || value === false || (Array.isArray(value) && value.length === 0);
  return Object.fromEntries(
    keys.filter((key) => !empty(item[key])).map((key) => [key, item[key]]),
  ) as unknown as ReportItem;
}

/** An item as a text of its own, to take it to another report. */
export const itemCopy = (item: ReportItem) => textWrite({ items: [itemWritten(item)] });

/** The items in a text that somebody pastes. Any other text has none. */
export const itemsPaste = (text: string): ReportItem[] => reportRead(text)?.items ?? [];

/** The text with other fields at the top. A field that says nothing is left out. */
export function reportSet(text: string, change: Partial<Omit<Report, "items">>): string {
  return (
    textEdit(text, (document) => {
      for (const [key, value] of Object.entries(change)) {
        if (value === "" || value === false || (Array.isArray(value) && !value.length)) document.delete(key);
        else if (document.has(key)) document.set(key, valueMerge(document, document.get(key, true), value, [key]));
        else if (isMap(document.contents)) {
          // The items are long, so what is short stands above them.
          const pairs = document.contents.items;
          const before = pairs.findIndex((pair) => String(pair.key) === "items");
          pairs.splice(before < 0 ? pairs.length : before, 0, document.createPair(key, value) as never);
        }
      }
    }) ?? text
  );
}

/**
 * The text with other items. An item that stays keeps its comments and its style, wherever it moves. For one that also
 * changes, `before` tells what it was, at the same index. A new item has nothing there.
 */
export function itemsSet(text: string, items: ReportItem[], before: (ReportItem | undefined)[] = []): string {
  // First only their order, in which equal items are found again, and then what is in them.
  const moved = before.some(Boolean)
    ? itemsWrite(
        text,
        items.map((item, index) => before[index] ?? item),
      )
    : text;
  return itemsWrite(moved, items.map(itemWritten));
}

const itemsWrite = (text: string, items: ReportItem[]) =>
  textEdit(text, (document) => {
    const before = document.get("items", true);
    if (isSeq(before) && before.items.length) {
      document.set("items", valueMerge(document, before, items, ["items"]));
    } else {
      document.set("items", valueCreate(document, items, ["items"]));
    }
    // A place is one thought, so it stays on one line.
    const after = document.get("items", true);
    for (const item of isSeq(after) ? after.items : []) {
      const place = isMap(item) ? item.get("place", true) : null;
      if (isMap(place)) place.flow = true;
    }
  }) ?? text;
