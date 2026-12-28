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
const shown = (input: Input, value: unknown) =>
  isDay(input) || isMoment(input)
    ? textOf(value)
        .replace(" ", "T")
        .slice(0, isDay(input) ? 10 : 16)
    : textOf(value);

/** The usual row, or the given one. What is missing in it is empty. */
export const valuesOf = (inputs: Input[], row?: Record<string, unknown>): Values =>
  Object.fromEntries(inputs.map((input) => [input.name, shown(input, row ? row[input.name] : input.typical)]));

/** What the server is asked about. An empty field is a missing value. */
export const rowOf = (inputs: Input[], values: Values): Record<string, unknown> =>
  Object.fromEntries(
    inputs.map((input) => {
      const text = (values[input.name] ?? "").trim();
      if (text === "") return [input.name, null];
      if (isBoolean(input)) return [input.name, text === "true"];
      return [input.name, isNumeric(input) && Number.isFinite(Number(text)) ? Number(text) : text];
    }),
  );
