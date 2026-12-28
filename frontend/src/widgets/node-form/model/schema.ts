import { useQuery } from "@tanstack/react-query";

import { flowSchemaOptions } from "@/entities/flow";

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
  /** Of an estimator: whether numbers are brought to the same scale for it. */
  scaled?: boolean;
  /** Of an algorithm for clusters: whether several numbers of them are tried. If not, it finds the number itself. */
  searched?: boolean;
  /** Of a preset: what it compares and how. */
  algorithms?: string[];
  trials?: number;
  ensemble?: string | null;
};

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
  options?: (SchemaOption | string)[];
  $defs?: Record<string, Schema>;
};

export type Definitions = Record<string, Schema>;

/** The JSON Schema of flow files. The forms are generated from it, and so is the completion of the editor. */
export const useFlowSchema = () => useQuery({ ...flowSchemaOptions, select: (data) => data as Schema });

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

/** The options of a field, as far as the engine describes them. */
export const optionsOf = (schema: Schema | undefined): SchemaOption[] =>
  (schema?.options ?? []).filter((item) => typeof item === "object");

/** The names of the metrics that the engine computes. */
export function useMetrics(): string[] {
  const { data } = useFlowSchema();
  const options = nodeSchema("train", data?.$defs ?? {})?.properties?.metric?.options ?? [];
  return options.filter((item) => typeof item === "string");
}
