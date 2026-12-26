/** A value of a YAML file as text. A list or a mapping has no text of its own, so it gives the fallback. */
export function textOf(value: unknown, fallback = ""): string {
  if (typeof value === "string") return value;
  return typeof value === "number" || typeof value === "boolean" || typeof value === "bigint"
    ? String(value)
    : fallback;
}
