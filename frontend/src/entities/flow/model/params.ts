import { t } from "@lingui/core/macro";

import type { Value } from "./graph";

/** A parameter as the manifest defines it. */
export type Param = { type: string; default: unknown; description?: string };

export const paramsOf = (manifest: Value) => (manifest.params ?? {}) as Record<string, Param>;

export const isNumber = (type: string) => type === "int" || type === "float";

/** The text of a field as the value that goes into the manifest. */
export const paramTyped = (type: string, text: string): unknown =>
  isNumber(type) ? Number(text) : type === "bool" ? text === "true" : text;

/** What is wrong with the text of a field. It can be left over from another type, which its input then does not show. */
export const paramProblem = (type: string, text: string): string | undefined => {
  if (!text) return undefined;
  if (isNumber(type) && !Number.isFinite(Number(text))) return t`Enter a number`;
  if (type === "date" && !/^\d{4,}-\d\d-\d\d$/.test(text)) return t`Enter a date`;
  if (type === "bool" && text !== "true" && text !== "false") return t`Enter true or false`;
  return undefined;
};
