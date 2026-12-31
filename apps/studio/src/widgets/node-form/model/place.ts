import { t } from "@lingui/core/macro";

import { type Files, nodeSet, type Value } from "@/entities/flow";
import { textOf } from "@/shared/lib/text";

/** What leads to the rows: a path of files, a table or a query, or a request to a web service. */
export type PlaceKind = "path" | "table" | "request";

const FILES = new Set(["local", "s3", "gcs", "azure", "sftp", "webdav", "sharepoint"]);

/** What a connection of a type holds. Nobody knows that of a type that a package adds, or of one without a binding. */
export function placeKindOf(type: string | undefined): PlaceKind | undefined {
  if (type === undefined) return undefined;
  if (type === "rest") return "request";
  return FILES.has(type) ? "path" : KNOWN_TABLES.has(type) ? "table" : undefined;
}
const KNOWN_TABLES = new Set([
  "database",
  "mysql",
  "sqlserver",
  "oracle",
  "snowflake",
  "bigquery",
  "databricks",
  "iceberg",
  "google_sheets",
  "hubspot",
]);

export const placeKind = (value: Value): PlaceKind =>
  value.request !== undefined ? "request" : value.table !== undefined || value.query !== undefined ? "table" : "path";

/** The fields that belong to one kind of place. They go when the dataset moves to another kind. */
const OWN: Record<PlaceKind, string[]> = {
  path: ["path", "format", "file_column", "incremental", "options"],
  table: ["table", "query", "refresh", "options"],
  request: ["request", "format", "refresh", "options"],
};

export function placeMove(files: Files, name: string, from: PlaceKind, to: PlaceKind): Files {
  const cleared = OWN[from].reduce((result, field) => nodeSet(result, name, [field], undefined), files);
  return nodeSet(cleared, name, [to], to === "request" ? { path: "" } : "");
}

/**
 * Whether a build reads only the files that are new or have changed. It needs a snapshot to keep the rows of the
 * others, and a column that says which rows belong to a file.
 */
export function incrementalSet(files: Files, name: string, value: Value, on: boolean, columns: string[]): Files {
  if (!on) return nodeSet(files, name, ["incremental"], undefined);
  const free = ["source_file", "source_file_2", "source_file_3"].find((column) => !columns.includes(column));
  const named = value.file_column === undefined ? nodeSet(files, name, ["file_column"], free ?? "source_path") : files;
  const stored = value.stored === undefined ? named : nodeSet(named, name, ["stored"], undefined);
  return nodeSet(stored, name, ["incremental"], true);
}

const suffixOf = (path: string) =>
  path
    .split("?")[0]
    ?.match(/\.([a-z0-9]+)$/i)?.[1]
    ?.toLowerCase() ?? "";

/** Whether a path can lead to more than one file. */
export const isSeveral = (path: string) => /[*?[]/.test(path) || (path !== "" && suffixOf(path) === "");

type FormatOption = { name: string; label: string; hint: string; choices?: Choices };
type Choices = {
  /** What counts as long as nothing is chosen. */
  unset: string;
  options: { value: string; label: string }[];
};

const SHEET = { label: t`Sheet`, hint: t`The name of the sheet. Empty is the first one` };
const DELIMITERS = [
  { value: ",", label: t`Comma` },
  { value: ";", label: t`Semicolon` },
  { value: "\t", label: t`Tab` },
  { value: "|", label: t`Pipe` },
];

/** The option of the reader or writer that most files of a format need. It gets a field of its own. */
export function formatOption(value: Value, written: boolean): FormatOption | undefined {
  const request = (value.request ?? {}) as Value;
  const suffix = suffixOf(textOf(value.path) || textOf(request.path));
  const format = textOf(value.format) || suffix;
  if (format === "csv" || format === "tsv") {
    const set = (value.options as Value | undefined)?.separator;
    const other = typeof set === "string" && !DELIMITERS.some((item) => item.value === set);
    return {
      name: "separator",
      label: t`Delimiter`,
      hint: t`What stands between two values`,
      choices: {
        unset: suffix === "tsv" ? "\t" : ",",
        options: other ? [...DELIMITERS, { value: set, label: set }] : DELIMITERS,
      },
    };
  }
  if (["excel", "xlsx", "xls"].includes(format)) return { name: written ? "worksheet" : "sheet_name", ...SHEET };
  return format === "ods" ? { name: "sheet_name", ...SHEET } : undefined;
}

/** A parameter of a request as it is typed. `007` stays a text, because only a number is sent as one. */
export function paramParse(text: string): unknown {
  const trimmed = text.trim();
  if (trimmed !== "" && String(Number(trimmed)) === trimmed) return Number(trimmed);
  if (trimmed.startsWith("[")) {
    try {
      return JSON.parse(trimmed.replaceAll("'", '"')) as unknown;
    } catch {
      return text;
    }
  }
  return text;
}
