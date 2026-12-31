/**
 * Transform types that the Studio has no entry for, because a package on the server adds them. The JSON Schema of the
 * engine says what they are called, what they do, and which ports they have.
 */
import { queryOptions } from "@tanstack/react-query";

import { flowSchemaGet } from "@/shared/api";

import type { Signature } from "./ports";

type Shape = {
  type?: string;
  const?: unknown;
  enum?: unknown[];
  anyOf?: Shape[];
  minimum?: number;
  $ref?: string;
};
type Part = {
  description?: string;
  properties?: Record<string, Shape>;
  required?: string[];
  ports?: Signature;
  lazy?: boolean;
};

export type Plugin = {
  type: string;
  /** What it does, in one sentence. */
  about: string;
  ports: Signature;
  /** Whether its rows show without a build. */
  lazy: boolean;
  /** The settings that a new one starts with. Empty ones are required, and the form points at them. */
  starts: Record<string, unknown>;
};

/** The JSON Schema of flow files. The forms, the completion of the editor and the types of plugins come from it. */
export const flowSchemaOptions = queryOptions({
  queryKey: ["schema", "flow"],
  queryFn: async () => (await flowSchemaGet({ throwOnError: true })).data as { $defs?: Record<string, unknown> },
  staleTime: Number.POSITIVE_INFINITY,
});

const EMPTY: Record<string, unknown> = { array: [], object: {}, boolean: false };

function startOf(shape: Shape, definitions: Record<string, unknown>): unknown {
  if (shape.$ref) return startOf((definitions[shape.$ref.split("/").at(-1) ?? ""] ?? {}) as Shape, definitions);
  if (shape.enum) return shape.enum[0];
  if (shape.type === "integer" || shape.type === "number") return shape.minimum ?? 1;
  return EMPTY[shape.type ?? ""] ?? "";
}

/** The first sentence of a description, without its full stop. */
const sentence = (text: string) => (text.split(/\.\s/)[0] ?? "").replaceAll(/\s+/g, " ").replace(/\.$/, "").trim();

/** The transform types in the schema, except the ones that the Studio knows. */
export function pluginsRead(definitions: Record<string, unknown>, known: readonly string[]): Plugin[] {
  return Object.values(definitions).flatMap((item) => {
    const { description = "", properties = {}, required = [], ports, lazy = false } = item as Part;
    const type = properties.type?.const;
    if (!ports || typeof type !== "string" || known.includes(type)) return [];
    const open = required.filter((name) => !["type", "inputs", "outputs"].includes(name));
    const starts = Object.fromEntries(open.map((name) => [name, startOf(properties[name] ?? {}, definitions)]));
    return [{ type, about: sentence(description), ports, lazy, starts }];
  });
}

let plugins: Plugin[] = [];
/** Files are read in many places that know no schema, so the types are remembered here once it is there. */
export const pluginOf = (type: string) => plugins.find((plugin) => plugin.type === type);
export const pluginsKnown = () => plugins;
export function pluginsLearn(found: Plugin[]) {
  plugins = found;
  return plugins;
}
