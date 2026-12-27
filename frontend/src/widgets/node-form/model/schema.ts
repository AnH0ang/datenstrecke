import { useQuery } from "@tanstack/react-query";

import { flowSchemaGet } from "@/shared/api";

export type Schema = {
  $ref?: string;
  type?: string;
  const?: unknown;
  enum?: string[];
  anyOf?: Schema[];
  oneOf?: Schema[];
  items?: Schema;
  properties?: Record<string, Schema>;
  additionalProperties?: Schema | boolean;
  patternProperties?: Record<string, Schema>;
  required?: string[];
  default?: unknown;
  description?: string;
  /** What a text names, such as a column. See `ops/fields.py` in the engine. */
  format?: string;
  maxItems?: number;
  title?: string;
  $defs?: Record<string, Schema>;
};

export type Definitions = Record<string, Schema>;

/** The JSON Schema of flow files. The forms are generated from it, and so is the completion of the editor. */
export const useFlowSchema = () =>
  useQuery({
    queryKey: ["schema", "flow"],
    queryFn: async () => (await flowSchemaGet({ throwOnError: true })).data as Schema,
    staleTime: Number.POSITIVE_INFINITY,
  });

/** Follows references and drops the null of an optional field. */
export function resolved(schema: Schema, definitions: Definitions): Schema {
  if (schema.$ref) {
    const { $ref, ...rest } = schema;
    return { ...resolved(definitions[$ref.split("/").at(-1) ?? ""] ?? {}, definitions), ...rest };
  }
  const variants = schema.anyOf?.filter((item) => item.type !== "null");
  if (variants?.length === 1 && variants[0]) {
    const { anyOf: _, ...rest } = schema;
    return { ...resolved(variants[0], definitions), ...rest };
  }
  return schema;
}

export function nodeSchema(type: string, definitions: Definitions): Schema | undefined {
  return Object.values(definitions).find((item) => item.properties?.type?.const === type);
}
