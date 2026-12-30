import type { CaptureResult } from "posthog-js/dist/module.full.no-external";

/** What only the app knows, for telling its own words and pages from the names in a project. */
export type Known = {
  /** Where the Studio is, such as `https://studio.example.com`. */
  origin: string;
  /** The pattern of a page, such as `/projects/$project/datasets/$node`. */
  pattern: (path: string) => string;
  /** Whether a text is one of the Studio, such as the one on a button. */
  own: (text: string) => boolean;
};

/** An address as the page it shows. What somebody has named or searched for is gone, and of other sites all but their name. */
export function placeOf(address: string, { origin, pattern }: Known): string {
  const url = new URL(address, origin);
  if (url.origin !== origin) return url.origin;
  const path = pattern(url.pathname);
  return address.startsWith("/") ? path : url.origin + path;
}

const ADDRESS = /^(https?:\/\/|\/)/;

function valueClean(value: unknown, known: Known): unknown {
  if (typeof value === "string")
    return ADDRESS.test(value) && URL.canParse(value, "http://x") ? placeOf(value, known) : value;
  if (Array.isArray(value)) return value.map((item) => valueClean(item, known));
  if (typeof value !== "object" || value === null) return value;
  const clean: Record<string, unknown> = {};
  for (const [key, item] of Object.entries(value)) {
    // Clicks of a heatmap are listed by the address of their page, and several can have the same pattern.
    const name = ADDRESS.test(key) ? placeOf(key, known) : key;
    const [before, after] = [clean[name], valueClean(item, known)];
    clean[name] = Array.isArray(before) && Array.isArray(after) ? [...before, ...after] : after;
  }
  return clean;
}

/** These are about the code. Every other error can quote a value, such as the one of `JSON.parse`. */
const OF_CODE = new Set(["TypeError", "ReferenceError", "RangeError"]);
const OF_REACT = /^Minified React error #\d+/;

function errorText(type: string, text: string): string {
  if (OF_CODE.has(type)) return text.replaceAll(/(["'`]).*?\1/g, "…");
  return OF_REACT.exec(text)?.[0] ?? type;
}

type Thrown = { type?: string; value?: string };

/**
 * An event without anything from a project: no names, no addresses, no texts but the ones of the Studio itself. A
 * recording is masked while it is made, see `client.ts`, and an answer to a survey stays as somebody has written it.
 */
export function eventClean(event: CaptureResult, known: Known): CaptureResult {
  // The title of a page has the name of what is open.
  const { $snapshot_data, $exception_list, title: _, ...rest } = event.properties;
  const properties: CaptureResult["properties"] = {};
  for (const [key, value] of Object.entries(rest))
    properties[key] = key.startsWith("$survey_") ? value : valueClean(value, known);
  if ($snapshot_data !== undefined) properties["$snapshot_data"] = $snapshot_data;
  if (Array.isArray($exception_list))
    properties["$exception_list"] = ($exception_list as Thrown[]).map((thrown) => ({
      ...thrown,
      value: errorText(thrown.type ?? "Error", thrown.value ?? ""),
    }));
  // What somebody has clicked on: a line for the element and the ones around it, and the text once more.
  if (typeof properties["$elements_chain"] === "string")
    properties["$elements_chain"] = properties["$elements_chain"].replaceAll(
      /text="((?:[^"\\]|\\.)*)"/g,
      (whole, text: string) => (known.own(text) ? whole : ""),
    );
  delete properties["$elements"];
  if (!known.own(String(properties["$el_text"]))) delete properties["$el_text"];
  return {
    ...event,
    properties,
    ...(event.$set && { $set: valueClean(event.$set, known) as CaptureResult["$set"] }),
    ...(event.$set_once && { $set_once: valueClean(event.$set_once, known) as CaptureResult["$set_once"] }),
  };
}

/** The attributes that say how something looks. The others can hold a name, such as a title or the address of a link. */
const LOOKS =
  /^(class|style|type|role|dir|hidden|open|disabled|colspan|rowspan|width|height|rel|media|_cssText|rr_.*|aria-(hidden|orientation|expanded|selected|checked|disabled|pressed|current|busy|invalid)|data-(state|slot|side|align|orientation|variant|size|active|selected|disabled|checked|collapsible|sidebar|mobile|inset|palette|font|code-font|text-size|outlines|corners|density|theme|current|spacing|index|plot|invalid|panel-size))$/;
const NAMES = /^(id|title|aria-.*|data-.*|(xlink:)?href)$/;

/** For a recording: an attribute stays when it only draws the page. */
export function attributeClean(name: string, value: string, element?: Element): string {
  if (LOOKS.test(name) || element?.tagName === "LINK") return value;
  const drawn = element?.namespaceURI === "http://www.w3.org/2000/svg" && !NAMES.test(name);
  return drawn ? value : "";
}
