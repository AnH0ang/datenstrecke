/** The plans of a forecast: values of columns that are known in advance, typed into a table. */
import type { ModelForecastOutputKnown } from "@/shared/api";
import { textOf } from "@/shared/lib/text";

export type Known = ModelForecastOutputKnown;
/** By column: a text for each step to come. */
export type Plans = Record<string, string[]>;

export const isYesNo = ({ type }: Pick<Known, "type">) => type === "Boolean";
const isNumeric = ({ type }: Pick<Known, "type">) => /^(U?Int|Float|Decimal)/.test(type);
/** A whole number of a column with whole numbers, or any number. Null for what is none. */
export const isValid = (column: Pick<Known, "type">, text: string) =>
  text.trim() === "" || !isNumeric(column) || (Number.isFinite(Number(text)) && fits(column, Number(text)));
const fits = ({ type }: Pick<Known, "type">, value: number) => !/^U?Int/.test(type) || Number.isInteger(value);

const shown = (value: unknown) =>
  typeof value === "number" && !Number.isInteger(value) ? String(Number(value.toPrecision(6))) : textOf(value);

/** What the table starts with. */
export const plansOf = (known: Known[]): Plans =>
  Object.fromEntries(known.map((column) => [column.name, column.values.map(shown)]));

/** The columns that somebody changed. Without a change nothing has to be asked. */
export const plansChanged = (known: Known[], plans: Plans): string[] =>
  known
    .filter(({ name, values }) => values.some((value, index) => shown(value) !== (plans[name]?.[index] ?? "")))
    .map(({ name }) => name);

/** What the server gets: every value of the changed columns, in their type. One that nobody touched keeps its digits. */
export const plansSent = (known: Known[], plans: Plans): Record<string, (boolean | number | string | null)[]> =>
  Object.fromEntries(
    known
      .filter(({ name }) => plansChanged(known, plans).includes(name))
      .map((column) => [
        column.name,
        column.values.map((value, index) => {
          const text = (plans[column.name]?.[index] ?? "").trim();
          if (text === shown(value)) return value as boolean | number | string | null;
          if (text === "") return null;
          if (isYesNo(column)) return text === "true";
          return isNumeric(column) ? Number(text) : text;
        }),
      ]),
  );

export const planSet = (plans: Plans, name: string, index: number, text: string): Plans => ({
  ...plans,
  [name]: (plans[name] ?? []).map((before, place) => (place === index ? text : before)),
});

/** The first value for every step. */
export const planRepeat = (plans: Plans, name: string): Plans => ({
  ...plans,
  [name]: (plans[name] ?? []).map(() => plans[name]?.[0] ?? ""),
});
