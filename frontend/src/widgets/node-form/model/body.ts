import { t } from "@lingui/core/macro";
import { parse, stringify } from "yaml";

import type { Value } from "@/entities/flow";

type Parsed = { value: Value | undefined; error?: undefined } | { error: string };

/** The body of a request as somebody typed or pasted it. JSON is YAML too, so both are fine. */
export function bodyParse(text: string): Parsed {
  if (!text.trim()) return { value: undefined };
  try {
    const value: unknown = parse(text);
    return typeof value === "object" && value !== null && !Array.isArray(value)
      ? { value: value as Value }
      : { error: t`Give names with values, such as limit: 100` };
  } catch (error) {
    // The first line says what is wrong, and the others draw where.
    return { error: (error as Error).message.split("\n")[0] ?? "" };
  }
}

/** As it stands in the flow, where a text of several lines keeps its lines. */
export const bodyShow = (value: Value | undefined) => (value && Object.keys(value).length ? stringify(value) : "");

const OF_POST = new Set(["method", "body", "encoding", "read_only"]);

/** A request as a GET. What only a POST can have goes, or it would be an error. */
export function requestWithoutBody(request: Value): Value {
  const kept = Object.fromEntries(Object.entries(request).filter(([name]) => !OF_POST.has(name)));
  if (!kept.pages) return kept;
  const pages = Object.entries(kept.pages as Value).filter(([name]) => name !== "sent_in");
  return { ...kept, pages: Object.fromEntries(pages) };
}
