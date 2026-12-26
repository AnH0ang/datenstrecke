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
  if (seconds < 60) return `${Math.round(seconds)} s`;
  if (seconds < 3600) return `${Math.floor(seconds / 60)} m ${Math.round(seconds % 60)} s`;
  return `${Math.floor(seconds / 3600)} h ${Math.round((seconds % 3600) / 60)} m`;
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

export const metric = (value: number | null | undefined) =>
  value === null || value === undefined
    ? "–"
    : Math.abs(value) >= 1000
      ? whole.format(Math.round(value))
      : value.toFixed(3);

export const plural = (value: number, one: string, many = `${one}s`) =>
  `${whole.format(value)} ${value === 1 ? one : many}`;

export const shortHash = (value: string) => value.slice(0, 7);
