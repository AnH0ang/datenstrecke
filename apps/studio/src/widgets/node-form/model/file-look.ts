import { t } from "@lingui/core/macro";

import type { Value } from "@/entities/flow";
import type { FileLookOutput } from "@/shared/api";

import { fileOptions } from "./file-options";

export type FileLook = FileLookOutput;

/** What a look at a file can find. All of it is set anew when somebody takes what the look says. */
const FOUND = [
  "separator",
  "encoding",
  "skip_lines",
  "decimal_comma",
  "thousands",
  "try_parse_dates",
  "schema_overrides",
  "sheet_name",
  "range",
];

/** The options of a dataset as a look at its file says, with the others that somebody has set. */
export const lookApply = (options: Value, look: FileLook): Value => ({
  ...Object.fromEntries(Object.entries(options).filter(([name]) => !FOUND.includes(name))),
  ...look.options,
});

/** The same look with another line as the header, because somebody knows better. */
export function headerMove(look: FileLook, number: number): FileLook {
  const options = Object.fromEntries(
    Object.entries(look.options).filter(([name]) => name !== "skip_lines" && name !== "range"),
  );
  if (!look.sheets.length)
    return { ...look, header: number, options: number > 1 ? { ...options, skip_lines: number - 1 } : options };
  const cells = look.lines.find((line) => line.number === number)?.cells ?? [];
  const letter = look.letters[cells.findIndex((cell) => cell.trim() !== "")] ?? look.letters[0] ?? "A";
  // The first line of a sheet is what is read anyway.
  return { ...look, header: number, options: number > 1 ? { ...options, range: `${letter}${number}` } : options };
}

/** The names of the columns in a file, as far as the look shows the line that holds them. */
export function namesSeen(look: FileLook, options: Value): string[] {
  const range = typeof options.range === "string" ? Number(options.range.match(/\d+/)?.[0]) : undefined;
  const number = range ?? (options.skip_lines === undefined ? look.header : Number(options.skip_lines) + 1);
  return (look.lines.find((line) => line.number === number)?.cells ?? []).filter((cell) => cell.trim() !== "");
}

/** What a look has found, in a few words. Empty when the file is written as most are. */
export function lookWords(look: FileLook, path: string): string {
  const { options } = look;
  const named = fileOptions({ path, options }, false).flatMap((option) => {
    if (option.kind !== "choice" || !option.names.some((name) => name in options)) return [];
    return option.choices.find((choice) => choice.value === option.read(options))?.label ?? [];
  });
  const texts = Object.keys((options.schema_overrides ?? {}) as Value).join(", ");
  return [
    ...named,
    ...(options.skip_lines === undefined ? [] : [t`header in line ${look.header}`]),
    ...(typeof options.range === "string" ? [t`from cell ${options.range}`] : []),
    ...(texts ? [t`${texts} as text`] : []),
  ].join(" · ");
}

/** What somebody should know after a file was read for the first time. */
export function lookNotes(look: FileLook, path: string): string[] {
  const words = lookWords(look, path);
  const [first, ...others] = look.sheets;
  return [
    ...(words ? [t`Read as: ${words}.`] : []),
    ...(others.length && look.sheet === first
      ? [t`This is the sheet ${first ?? ""}. There are also: ${others.join(", ")}.`]
      : []),
    ...(look.unsure.length
      ? [t`In ${look.unsure.join(", ")}, 1.234 counts as a bit more than 1. If it is a thousand, change Numbers.`]
      : []),
  ];
}
