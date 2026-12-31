import { plural, t } from "@lingui/core/macro";
import { format, formatDistanceToNowStrict, isThisYear } from "date-fns";

import { dates, day, language } from "@/shared/i18n";

const compact = new Intl.NumberFormat(language, { notation: "compact", maximumFractionDigits: 1 });
const whole = new Intl.NumberFormat(language);
const short = new Intl.NumberFormat(language, { maximumSignificantDigits: 4 });

export const count = (value: number) => whole.format(value);

/** A number with as many decimals as given, also when they are zero. */
export const fixed = (value: number, digits: number) =>
  value.toLocaleString(language, {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
    useGrouping: false,
  });

/** A share between 0 and 1, "12.5%". */
export const percent = (value: number, digits = 0) =>
  value.toLocaleString(language, {
    style: "percent",
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
    useGrouping: false,
  });

/** "a, b and c" */
export const listed = (items: string[]) => new Intl.ListFormat(language, { type: "conjunction" }).format(items);
/** "a, b or c" */
export const eitherOf = (items: string[]) => new Intl.ListFormat(language, { type: "disjunction" }).format(items);

/** So many of a unit of time, as flow files name them. Another word is one that a plugin brings, and stays as it is. */
export function units(value: number, unit: string): string {
  switch (unit) {
    case "second":
      return plural(value, { one: "# second", other: "# seconds" });
    case "minute":
      return plural(value, { one: "# minute", other: "# minutes" });
    case "hour":
      return plural(value, { one: "# hour", other: "# hours" });
    case "day":
      return plural(value, { one: "# day", other: "# days" });
    case "week":
      return plural(value, { one: "# week", other: "# weeks" });
    case "month":
      return plural(value, { one: "# month", other: "# months" });
    case "quarter":
      return plural(value, { one: "# quarter", other: "# quarters" });
    case "year":
      return plural(value, { one: "# year", other: "# years" });
    case "step":
      return plural(value, { one: "# step", other: "# steps" });
    default:
      return `${whole.format(value)} ${unit}`;
  }
}

/** "5,000 rows", "1.2M rows" */
export function rows(value: number | null | undefined): string {
  if (value === null || value === undefined) return "–";
  return value >= 1_000_000 ? t`${compact.format(value)} rows` : plural(value, { one: "# row", other: "# rows" });
}

export function bytes(value: number | null | undefined): string {
  if (value === null || value === undefined) return "–";
  const units = ["B", "kB", "MB", "GB", "TB"];
  const power = value > 0 ? Math.min(Math.floor(Math.log10(value) / 3), units.length - 1) : 0;
  const scaled = value / 1000 ** power;
  return `${scaled >= 100 || power === 0 ? Math.round(scaled) : fixed(scaled, 1)} ${units[power]}`;
}

export function duration(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined) return "–";
  if (seconds < 1) return "< 1 s";
  // Rounded before it is divided. The other way round, 59.6 seconds would be "60 s".
  const [rounded, minutes] = [Math.round(seconds), Math.round(seconds / 60)];
  if (rounded < 60) return `${rounded} s`;
  if (rounded < 3600) return t`${Math.floor(rounded / 60)} m ${rounded % 60} s`;
  return t`${Math.floor(minutes / 60)} h ${minutes % 60} m`;
}

export const ago = (value: string) => {
  const time = new Date(value);
  return Math.abs(Date.now() - time.getTime()) < 10_000
    ? t`just now`
    : formatDistanceToNowStrict(time, { addSuffix: true, locale: dates });
};

/** A date in a pattern of date-fns. `day` stands for the day and the month, which each language writes its own way. */
export const dated = (time: Date, pattern: string) => format(time, pattern.replace("{day}", day), { locale: dates });

export const moment = (value: string) => {
  const time = new Date(value);
  return dated(time, isThisYear(time) ? "{day}, HH:mm" : "{day} yyyy, HH:mm");
};

/** A metric. One that stands next to another, such as a spread, takes as many digits as that one. */
export const metric = (value: number | null | undefined, beside = value) =>
  value === null || value === undefined
    ? "–"
    : Math.abs(beside ?? value) >= 1000 || (Number.isInteger(value) && Math.abs(value) > 1)
      ? whole.format(Math.round(value))
      : fixed(value, 3);

/** A number out of the data, with as many digits as help to read it, or with more. */
export function figure(value: number, more = 0): string {
  if (Number.isInteger(value)) return whole.format(value);
  if (!more) return Math.abs(value) >= 10_000 ? whole.format(Math.round(value)) : short.format(value);
  const digits = Math.max(4, Math.trunc(Math.abs(value)).toString().length) + more;
  return new Intl.NumberFormat(language, { maximumSignificantDigits: Math.min(digits, 21) }).format(value);
}

/** A value of a row as text. A number with many digits is cut to the ones that help to read it. */
export const brief = (text: string) => (/^-?\d+\.\d{4,}(e[+-]?\d+)?$/i.test(text) ? figure(Number(text)) : text);

/** A share of a whole, "12.5%". What is there but rounds to nothing still shows. */
export function share(part: number, total: number): string {
  if (!part || !total) return percent(0);
  return part / total < 0.001 ? `< ${percent(0.001, 1)}` : percent(part / total, 1);
}

/** How far values lie apart: their standard deviation. Null for a single one. */
export function spread(values: number[]): number | null {
  if (values.length < 2) return null;
  const mean = values.reduce((sum, value) => sum + value, 0) / values.length;
  return Math.sqrt(values.reduce((sum, value) => sum + (value - mean) ** 2, 0) / (values.length - 1));
}

export const shortHash = (value: string) => value.slice(0, 7);
