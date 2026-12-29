/** A word of the API, such as the status of a run, as it stands on a badge. */
export const capital = (text: string) => text.charAt(0).toUpperCase() + text.slice(1);

/** A value of a YAML file as text. A list or a mapping has no text of its own, so it gives the fallback. */
export function textOf(value: unknown, fallback = ""): string {
  if (typeof value === "string") return value;
  return typeof value === "number" || typeof value === "boolean" || typeof value === "bigint"
    ? String(value)
    : fallback;
}
