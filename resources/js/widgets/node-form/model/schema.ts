import { useQuery } from "@tanstack/react-query";

import { flowSchemaGet } from "@/shared/api";

/** What the engine offers for a field, with more than its bare value. */
export type SchemaOption = {
  value: string;
  label: string;
  hint: string;
  /** Of an estimator or an algorithm: what it learns. */
  task?: string;
  /** Of an estimator: the arguments that are usually set, and the values that a search tries. */
  params?: string[];
  space?: Record<string, Record<string, unknown>>;
  /** Of a preset: what it compares and how. */
  algorithms?: string[];
  trials?: number;
  ensemble?: string | null;
};

export type Schema = {
  $ref?: string;
  type?: string | string[];
  const?: unknown;
  /** `resolved` drops the null of an optional field. */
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
  options?: (SchemaOption | string)[];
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
  if (Array.isArray(schema.type)) {
    const [type, ...others] = schema.type.filter((item) => item !== "null");
    const plain = { ...schema, type: others.length ? [type, ...others].filter((item) => item !== undefined) : type };
    return schema.enum ? { ...plain, enum: schema.enum.filter((item: string | null) => item !== null) } : plain;
  }
  return schema;
}

export function nodeSchema(type: string, definitions: Definitions): Schema | undefined {
  return Object.values(definitions).find((item) => item.properties?.type?.const === type);
}

/** The options of a field, as far as the engine describes them. */
export const optionsOf = (schema: Schema | undefined): SchemaOption[] =>
  (schema?.options ?? []).filter((item) => typeof item === "object");

/** The names of the metrics that the engine computes. */
export function useMetrics(): string[] {
  const { data } = useFlowSchema();
  const options = nodeSchema("train", data?.$defs ?? {})?.properties?.metric?.options ?? [];
  return options.filter((item) => typeof item === "string");
}
