import { t } from "@lingui/core/macro";
import cronstrue from "cronstrue";
import "cronstrue/locales/de";

import { type Param, paramProblem, paramTyped, type Value } from "@/entities/flow";
import { language } from "@/shared/i18n";
import { eitherOf, units } from "@/shared/lib/format";

/** What makes a trigger start. In the manifest, it is the field with this name. */
export type Start = "cron" | "watch" | "after" | "webhook";

/** A trigger as the form edits it: the fields of every start, of which one counts. */
export type Draft = {
  name: string;
  start: Start;
  cron: string;
  timezone: string;
  /** What a watch looks at. */
  subject: "datasets" | "query";
  datasets: string[];
  connection: string;
  query: string;
  every: string;
  after: string;
  build: string[];
  params: Record<string, string>;
};

/** A trigger in the manifest. */
export type Written = {
  cron?: string;
  watch?: { datasets?: string[]; connection?: string; query?: string; every?: string };
  after?: string;
  webhook?: boolean;
  timezone?: string;
  build?: string[];
  params?: Value;
};

export const EVERY = "10m";

export const FRESH: Draft = {
  name: "",
  start: "cron",
  cron: "0 5 * * *",
  timezone: Intl.DateTimeFormat().resolvedOptions().timeZone,
  subject: "datasets",
  datasets: [],
  connection: "",
  query: "",
  every: EVERY,
  after: "",
  build: [],
  params: {},
};

export const startOf = ({ watch, after, webhook }: Written): Start =>
  watch ? "watch" : after ? "after" : webhook ? "webhook" : "cron";

/** A trigger of the manifest for the form. What it leaves out has the default of the engine. */
export const draftOf = (name: string, written: Written): Draft => ({
  ...FRESH,
  name,
  start: startOf(written),
  cron: written.cron ?? FRESH.cron,
  timezone: written.timezone ?? "UTC",
  subject: written.watch?.query ? "query" : "datasets",
  datasets: written.watch?.datasets ?? [],
  connection: written.watch?.connection ?? "",
  query: written.watch?.query ?? "",
  every: written.watch?.every ?? EVERY,
  after: written.after ?? "",
  build: written.build ?? [],
  params: Object.fromEntries(Object.entries(written.params ?? {}).map(([key, value]) => [key, String(value)])),
});

/** What the form writes into the manifest. A parameter that was left empty keeps its value of the project. */
export function writtenOf(draft: Draft, known: Record<string, Param>): Written {
  const watched =
    draft.subject === "query"
      ? { connection: draft.connection, query: draft.query.trim() }
      : { datasets: draft.datasets };
  const starts = {
    cron: { cron: draft.cron },
    watch: { watch: { ...watched, every: draft.every } },
    after: { after: draft.after },
    webhook: { webhook: true },
  };
  const given = Object.entries(draft.params).filter(([, text]) => text !== "");
  const params = Object.fromEntries(
    given.map(([name, text]) => [name, paramTyped(known[name]?.type ?? "string", text)]),
  );
  return {
    ...starts[draft.start],
    timezone: draft.timezone,
    build: draft.build,
    ...(given.length ? { params } : {}),
  };
}

/** Whether everything that this start needs is there. */
export function isReady(draft: Draft, known: Record<string, Param>): boolean {
  const starts = {
    cron: inWords(draft.cron) !== null,
    watch: draft.subject === "query" ? draft.connection !== "" && draft.query.trim() !== "" : draft.datasets.length > 0,
    after: draft.after !== "",
    webhook: true,
  };
  const fits = Object.entries(draft.params).every(([name, text]) => !paramProblem(known[name]?.type ?? "string", text));
  return draft.name !== "" && starts[draft.start] && draft.build.length > 0 && fits;
}

export function inWords(cron: string): string | null {
  try {
    return cronstrue.toString(cron, { locale: language, use24HourTimeFormat: true, throwExceptionOnParseError: true });
  } catch {
    return null;
  }
}

const UNITS: Record<string, string> = { s: "second", m: "minute", h: "hour", d: "day", w: "week" };

/** Apart from the others, because many languages leave out the number here. */
const ONE: Record<string, string> = {
  s: t`Every second`,
  m: t`Every minute`,
  h: t`Every hour`,
  d: t`Every day`,
  w: t`Every week`,
};

/** An interval such as 5m, for a person. */
export function everyText(every: string): string {
  const [, count, unit = ""] = /^(\d+)([smhdw])$/.exec(every) ?? [];
  if (count === "1") return ONE[unit] ?? "";
  return t`Every ${count ? units(Number(count), UNITS[unit] ?? "") : every}`;
}

/** When a trigger starts, for a person. */
export function startText(written: Written): string {
  const { cron = "", watch, after } = written;
  switch (startOf(written)) {
    case "watch":
      return watch?.query
        ? t`When a query on ${watch.connection ?? ""} changes`
        : t`When ${eitherOf(watch?.datasets ?? [])} changes`;
    case "after":
      return t`After ${after ?? ""} has succeeded`;
    case "webhook":
      return t`When its address is called`;
    default:
      return inWords(cron) ?? cron;
  }
}
