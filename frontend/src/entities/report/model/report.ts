import { t } from "@lingui/core/macro";
import { parseDocument } from "yaml";

export type Width = "quarter" | "third" | "half" | "two_thirds" | "full";
export const WIDTHS: Record<Width, string> = {
  quarter: t`A quarter`,
  third: t`A third`,
  half: t`Half`,
  two_thirds: t`Two thirds`,
  full: t`Whole row`,
};

/** A column by which readers narrow down a report. */
export type ReportFilter = { column: string; label?: string };

/** One part of a report as it stands in the file. A chart has its settings beside these fields. */
export type ReportItem = {
  type: "chart" | "table" | "text";
  title?: string;
  hide_title?: boolean;
  /** A sentence below the title. */
  note?: string;
  width?: Width;
  /** Where it stands and how large it is. `placeRead` tells whether that makes sense. */
  place?: unknown;
  dataset?: string;
  query?: string;
  filters?: unknown;
  rows?: number;
  text?: string;
  [setting: string]: unknown;
};
export type Report = {
  title: string;
  description: string;
  viewers: boolean;
  /** The e-mail channels that get it when its data is new, as the file writes it. */
  send_to: string[];
  filters: ReportFilter[];
  items: ReportItem[];
};

const TYPES = ["chart", "table", "text"];

/** A report from its file, or null for text that is none. The engine says what is wrong with it. */
export function reportRead(text: string): Report | null {
  const document = parseDocument(text, { version: "1.2" });
  const value: unknown = document.errors.length ? null : document.toJS();
  if (typeof value !== "object" || value === null) return null;
  const { title, description, viewers, send_to, filters, items } = value as Record<string, unknown>;
  return {
    title: typeof title === "string" ? title : "",
    description: typeof description === "string" ? description : "",
    viewers: viewers === true,
    send_to: Array.isArray(send_to) ? send_to.filter((name) => typeof name === "string") : [],
    filters: Array.isArray(filters)
      ? filters.flatMap((filter: Partial<ReportFilter> | null) =>
          typeof filter?.column === "string"
            ? [{ column: filter.column, ...(typeof filter.label === "string" ? { label: filter.label } : {}) }]
            : [],
        )
      : [],
    items: Array.isArray(items)
      ? items.filter((item: Partial<ReportItem> | null): item is ReportItem => TYPES.includes(item?.type ?? ""))
      : [],
  };
}

export const FOLDER = "reports/";
export const reportFile = (name: string) => `${FOLDER}${name}.yaml`;
export const isReport = (path: string) => /^reports\/[^/]+\.ya?ml$/.test(path);

/** The name of a file for a title. Letters lose their accents, because the name is a part of an address. */
export function reportName(title: string, taken: string[]): string {
  const plain = title
    .normalize("NFKD")
    .toLowerCase()
    .replaceAll(/\p{M}/gu, "")
    .replaceAll(/[^a-z0-9]+/g, "_")
    .replaceAll(/^[^a-z]+|_+$/g, "")
    .slice(0, 60);
  const stem = plain || "report";
  let [name, number] = [stem, 2];
  while (taken.includes(name)) name = `${stem}_${number++}`;
  return name;
}
