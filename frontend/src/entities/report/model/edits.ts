import { isMap, isSeq } from "yaml";

import { textEdit, textWrite, valueCreate, valueMerge } from "@/entities/flow/@x/report";

import type { Report, ReportItem } from "./report";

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
const FIRST = ["type", "title", "dataset", "query", "filters", "kind", "x", "row", "y", "measure", "color"];

/** An item without its empty fields, with the important ones first. */
export function itemWritten(item: ReportItem): ReportItem {
  const keys = [...FIRST, ...Object.keys(item).filter((key) => !FIRST.includes(key) && key !== "width"), "width"];
  const empty = (value: unknown) =>
    value === undefined || value === "" || value === false || (Array.isArray(value) && value.length === 0);
  return Object.fromEntries(
    keys.filter((key) => !empty(item[key])).map((key) => [key, item[key]]),
  ) as unknown as ReportItem;
}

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

/** The text with other items. An item that stays keeps its comments and its style, wherever it moves. */
export function itemsSet(text: string, items: ReportItem[]): string {
  return (
    textEdit(text, (document) => {
      const before = document.get("items", true);
      const written = items.map(itemWritten);
      if (isSeq(before) && before.items.length) {
        document.set("items", valueMerge(document, before, written, ["items"]));
      } else {
        document.set("items", valueCreate(document, written, ["items"]));
      }
    }) ?? text
  );
}
