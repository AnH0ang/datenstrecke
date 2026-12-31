/** The fields of JSON objects with their Polars types, read from some values of the column. */

const DEPTH = 3;

function typeOf(value: unknown): string | null {
  if (typeof value === "boolean") return "Boolean";
  if (typeof value === "number") return Number.isInteger(value) ? "Int64" : "Float64";
  if (typeof value === "string") return "String";
  if (Array.isArray(value)) {
    const inner = value.map(typeOf).reduce(wider, null);
    return inner && !inner.startsWith("List") ? `List(${inner})` : null;
  }
  return null;
}

/** A type that holds both. */
function wider(one: string | null, other: string | null): string | null {
  if (one === null || one === other) return other;
  if (other === null) return one;
  const numbers = new Set(["Int64", "Float64"]);
  return numbers.has(one) && numbers.has(other) ? "Float64" : "String";
}

/** Field to type, with dots for a field inside another one. Texts that are no object count for nothing. */
export function fieldsInfer(texts: string[]): Record<string, string> {
  const types = new Map<string, string>();
  const visit = (object: Record<string, unknown>, path: string, depth: number) => {
    for (const [name, value] of Object.entries(object)) {
      // A dot or a blank in a name cannot be told from the path.
      if (!/^\w+$/.test(name)) continue;
      const inside = typeof value === "object" && value !== null && !Array.isArray(value);
      if (inside && depth < DEPTH) visit(value as Record<string, unknown>, `${path}${name}.`, depth + 1);
      const type = wider(types.get(path + name) ?? null, typeOf(value));
      if (type) types.set(path + name, type);
    }
  };
  for (const text of texts) {
    try {
      const value: unknown = JSON.parse(text);
      if (typeof value === "object" && value !== null && !Array.isArray(value))
        visit(value as Record<string, unknown>, "", 1);
    } catch {
      continue;
    }
  }
  return Object.fromEntries(types);
}
