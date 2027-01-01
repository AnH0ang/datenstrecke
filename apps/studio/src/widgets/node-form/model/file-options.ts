import { t } from "@lingui/core/macro";

import type { Value } from "@/entities/flow";
import { textOf } from "@/shared/lib/text";

import { formatName } from "./place";

/**
 * One setting that says how a file is written. Most are one option of the reader or writer. The signs in a number are
 * two, and the line of the header is one that counts from 0.
 */
export type FileOption = {
  id: string;
  label: string;
  hint?: string;
  /** The options that it stands for. They don't stand in the list of the others. */
  names: string[];
  read: (options: Value) => string;
  /** What is set for a value. Nothing where the value is the usual one. */
  write: (value: string) => Value;
} & (
  | { kind: "choice"; choices: { value: string; label: string }[] }
  | { kind: "text" | "number" | "sheet"; placeholder?: string }
  | { kind: "switch" }
);

const DELIMITERS = [
  { value: ",", label: t`Comma` },
  { value: ";", label: t`Semicolon` },
  { value: "\t", label: t`Tab` },
  { value: "|", label: t`Pipe` },
];
const ENCODINGS = [
  { value: "utf8", label: "UTF-8" },
  { value: "cp1252", label: "Windows" },
  { value: "cp850", label: "DOS" },
  { value: "utf-16", label: "UTF-16" },
];
/** The decimal sign, and behind it the one between the thousands. */
const NUMBERS = [
  { value: ".", label: "1234.56" },
  { value: ",.", label: "1.234,56" },
  { value: ",", label: "1234,56" },
  { value: ".,", label: "1,234.56" },
  { value: ".'", label: "1'234.56" },
  { value: ", ", label: "1 234,56" },
];

/** A value that the flow has and the list doesn't is a choice as well. */
const withOwn = (choices: { value: string; label: string }[], value: string) =>
  choices.some((item) => item.value === value) ? choices : [...choices, { value, label: value }];

const plain = (name: string, usual: string) => ({
  names: [name],
  read: (options: Value) => textOf(options[name], usual),
  write: (value: string): Value => (value === usual ? {} : { [name]: value }),
});

const numbers: Pick<FileOption, "names" | "read" | "write"> = {
  names: ["decimal_comma", "thousands"],
  read: (options) => `${options.decimal_comma ? "," : "."}${textOf(options.thousands)}`,
  write: (value) => ({
    ...(value.startsWith(",") ? { decimal_comma: true } : {}),
    ...(value.length > 1 ? { thousands: value.slice(1) } : {}),
  }),
};

const headerLine: Pick<FileOption, "names" | "read" | "write"> = {
  names: ["skip_lines"],
  read: (options) => String(Number(options.skip_lines ?? 0) + 1),
  write: (value) => (Number(value) > 1 ? { skip_lines: Math.floor(Number(value)) - 1 } : {}),
};

/** The settings that files of a format need, in the order of the form. `written` is a dataset that a transform writes. */
export function fileOptions(value: Value, written: boolean): FileOption[] {
  const options = (value.options ?? {}) as Value;
  const format = formatName(value);
  const sheet = (name: string): FileOption => ({
    id: "sheet",
    kind: "sheet",
    label: t`Sheet`,
    hint: t`The name of the sheet. Empty is the first one`,
    ...plain(name, ""),
  });
  if (format === "excel" && written) return [sheet("worksheet")];
  if (format === "ods") return [sheet("sheet_name")];
  if (format === "excel")
    return [
      sheet("sheet_name"),
      {
        id: "range",
        kind: "text",
        label: t`Range`,
        hint: t`Where the table is, with its header: A3 and all below it, or B4:H60. Empty is the whole sheet`,
        placeholder: "A1",
        ...plain("range", ""),
      },
    ];
  if (format !== "csv" && format !== "tsv") return [];
  const separator = plain("separator", format === "tsv" ? "\t" : ",");
  const delimiter: FileOption = {
    id: "separator",
    kind: "choice",
    label: t`Delimiter`,
    choices: withOwn(DELIMITERS, separator.read(options)),
    ...separator,
  };
  if (written) return [delimiter];
  const encoding = plain("encoding", "utf8");
  return [
    delimiter,
    {
      id: "numbers",
      kind: "choice",
      label: t`Numbers`,
      choices: withOwn(NUMBERS, numbers.read(options)),
      ...numbers,
    },
    {
      id: "encoding",
      kind: "choice",
      label: t`Encoding`,
      choices: withOwn(ENCODINGS, encoding.read(options)),
      ...encoding,
    },
    { id: "header", kind: "number", label: t`Header in line`, ...headerLine },
    {
      id: "dates",
      kind: "switch",
      label: t`Look for dates`,
      hint: t`Reads texts such as 31.12.2026 as dates`,
      names: ["try_parse_dates"],
      read: (found) => (found.try_parse_dates === true ? "on" : ""),
      write: (on) => (on ? { try_parse_dates: true } : {}),
    },
  ];
}

const without = (options: Value, names: string[]): Value =>
  Object.fromEntries(Object.entries(options).filter(([name]) => !names.includes(name)));

/** The options with one setting changed. */
export const fileOptionSet = (options: Value, option: FileOption, value: string): Value => ({
  ...without(options, option.names),
  ...option.write(value),
});

/** The options that have no field of their own, and the ones that do. */
export function optionsSplit(options: Value, fields: FileOption[]): { own: Value; others: Value } {
  const names = fields.flatMap((field) => field.names);
  return {
    own: Object.fromEntries(Object.entries(options).filter(([name]) => names.includes(name))),
    others: without(options, names),
  };
}
