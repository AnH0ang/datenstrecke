import { format, formatDistanceToNowStrict, isThisYear } from "date-fns";

const compact = new Intl.NumberFormat("en", { notation: "compact", maximumFractionDigits: 1 });
const whole = new Intl.NumberFormat("en");

export const count = (value: number) => whole.format(value);

/** "5,000 rows", "1.2M rows" */
export const rows = (value: number | null | undefined) =>
  value === null || value === undefined
    ? "–"
    : `${value >= 1_000_000 ? compact.format(value) : whole.format(value)} ${value === 1 ? "row" : "rows"}`;

export function bytes(value: number | null | undefined): string {
  if (value === null || value === undefined) return "–";
  const units = ["B", "kB", "MB", "GB", "TB"];
  const power = value > 0 ? Math.min(Math.floor(Math.log10(value) / 3), units.length - 1) : 0;
  const scaled = value / 1000 ** power;
  return `${scaled >= 100 || power === 0 ? Math.round(scaled) : scaled.toFixed(1)} ${units[power]}`;
}

export function duration(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined) return "–";
  if (seconds < 1) return "< 1 s";
  // Rounded before it is divided. The other way round, 59.6 seconds would be "60 s".
  const [rounded, minutes] = [Math.round(seconds), Math.round(seconds / 60)];
  if (rounded < 60) return `${rounded} s`;
  if (rounded < 3600) return `${Math.floor(rounded / 60)} m ${rounded % 60} s`;
  return `${Math.floor(minutes / 60)} h ${minutes % 60} m`;
}

export const ago = (value: string) => {
  const time = new Date(value);
  return Math.abs(Date.now() - time.getTime()) < 10_000
    ? "just now"
    : formatDistanceToNowStrict(time, { addSuffix: true });
};

export const moment = (value: string) => {
  const time = new Date(value);
  return format(time, isThisYear(time) ? "d MMM, HH:mm" : "d MMM yyyy, HH:mm");
};

/** A metric. One that stands next to another, such as a spread, takes as many digits as that one. */
export const metric = (value: number | null | undefined, beside = value) =>
  value === null || value === undefined
    ? "–"
    : Math.abs(beside ?? value) >= 1000 || (Number.isInteger(value) && Math.abs(value) > 1)
      ? whole.format(Math.round(value))
      : value.toFixed(3);

const short = new Intl.NumberFormat("en", { maximumSignificantDigits: 4 });

/** A number out of the data, with as many digits as help to read it, or with more. */
export function figure(value: number, more = 0): string {
  if (Number.isInteger(value)) return whole.format(value);
  if (!more) return Math.abs(value) >= 10_000 ? whole.format(Math.round(value)) : short.format(value);
  const digits = Math.max(4, Math.trunc(Math.abs(value)).toString().length) + more;
  return new Intl.NumberFormat("en", { maximumSignificantDigits: Math.min(digits, 21) }).format(value);
}

/** A value of a row as text. A number with many digits is cut to the ones that help to read it. */
export const brief = (text: string) => (/^-?\d+\.\d{4,}(e[+-]?\d+)?$/i.test(text) ? figure(Number(text)) : text);

/** A share of a whole, "12.5%". What is there but rounds to nothing still shows. */
export function share(part: number, total: number): string {
  if (!part || !total) return "0%";
  const percent = (part / total) * 100;
  return percent < 0.1 ? "< 0.1%" : `${percent.toFixed(1)}%`;
}

export const plural = (value: number, one: string, many = `${one}s`) =>
  `${whole.format(value)} ${value === 1 ? one : many}`;

/** How far values lie apart: their standard deviation. Null for a single one. */
export function spread(values: number[]): number | null {
  if (values.length < 2) return null;
  const mean = values.reduce((sum, value) => sum + value, 0) / values.length;
  return Math.sqrt(values.reduce((sum, value) => sum + (value - mean) ** 2, 0) / (values.length - 1));
}

export const shortHash = (value: string) => value.slice(0, 7);
