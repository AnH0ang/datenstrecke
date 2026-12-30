/** What a reader has chosen in the filters of a report. */
import { format, parseISO, subDays, subMonths } from "date-fns";

import { figure, plural } from "@/shared/lib/format";

import type { Choice } from "./search";
import type { FilterAnswer } from "./use-report";

/** The choices with another one for a column. One that chooses nothing is left out. */
export function choiceSet(choices: Choice[], next: Choice): Choice[] {
  const says = Boolean(next.values?.length || next.low || next.high);
  const others = choices.filter(({ column }) => column !== next.column);
  return says ? [...others, next] : others;
}

const day = (text: string) => format(parseISO(text), "d MMM yyyy");

/** A choice in a few words, for the button of its filter. Empty when nothing is chosen. */
export function choiceText({ kind }: Pick<FilterAnswer, "kind">, choice: Choice | undefined): string {
  if (!choice) return "";
  if (choice.values?.length)
    return choice.values.length > 2 ? plural(choice.values.length, "value") : choice.values.join(", ");
  const shown = (end: string) => (kind === "time" ? day(end) : figure(Number(end)));
  if (choice.low && choice.high)
    return choice.low === choice.high ? shown(choice.low) : `${shown(choice.low)} to ${shown(choice.high)}`;
  return choice.low ? `from ${shown(choice.low)}` : choice.high ? `up to ${shown(choice.high)}` : "";
}

const written = (date: Date) => format(date, "yyyy-MM-dd");

/**
 * Spans that people often look at, up to the newest day in the data. Today would leave a report empty whose data is a
 * week old. A span that is longer than the data is no choice.
 */
export function spansOf({ low, high }: Pick<FilterAnswer, "low" | "high">): { label: string; low: string }[] {
  if (!high) return [];
  const last = parseISO(high);
  return [
    { label: "Last 7 days", low: written(subDays(last, 6)) },
    { label: "Last 30 days", low: written(subDays(last, 29)) },
    { label: "Last 90 days", low: written(subDays(last, 89)) },
    { label: "Last 12 months", low: written(subDays(subMonths(last, 12), -1)) },
  ].filter((span) => span.low > low);
}
