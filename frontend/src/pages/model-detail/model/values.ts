/** The values of the what-if form. They are typed as text and become what the column holds when they are sent. */
import type { Version } from "@/shared/api";
import { textOf } from "@/shared/lib/text";

export type Input = Version["inputs"][number];
export type Values = Record<string, string>;

export const isBoolean = (input: Input) => input.type === "Boolean";
export const isNumeric = (input: Input) => /^(U?Int|Float|Decimal)/.test(input.type);

export const isDay = (input: Input) => input.type === "Date";
export const isMoment = (input: Input) => input.type.startsWith("Datetime");

/** A value as the control of its column takes it. The one for dates knows neither seconds nor a time zone. */
const shown = (input: Input, value: unknown) => {
  if (isDay(input) || isMoment(input))
    return textOf(value)
      .replace(" ", "T")
      .slice(0, isDay(input) ? 10 : 16);
  // An average can have sixteen digits. Six are enough to read it and to change it.
  return typeof value === "number" && !Number.isInteger(value) ? String(Number(value.toPrecision(6))) : textOf(value);
};

export type Row = Record<string, unknown>;

/** The usual value of each column. */
export const rowUsual = (inputs: Input[]): Row =>
  Object.fromEntries(inputs.map((input) => [input.name, input.typical]));

/** What the form shows of a row. What is missing in it is empty. */
export const valuesOf = (inputs: Input[], row: Row): Values =>
  Object.fromEntries(inputs.map((input) => [input.name, shown(input, row[input.name])]));

/** What the server is asked about. An empty field is a missing value.
 *
 * A number that nobody has changed keeps all the digits that it has in `row`, which the form was filled from. */
export const rowOf = (inputs: Input[], values: Values, row: Row): Row =>
  Object.fromEntries(
    inputs.map((input) => {
      const text = (values[input.name] ?? "").trim();
      if (text === "") return [input.name, null];
      if (isBoolean(input)) return [input.name, text === "true"];
      if (isNumeric(input) && text === shown(input, row[input.name])) return [input.name, row[input.name]];
      return [input.name, isNumeric(input) && Number.isFinite(Number(text)) ? Number(text) : text];
    }),
  );
