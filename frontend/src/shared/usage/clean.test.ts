import type { CaptureResult } from "posthog-js/dist/module.full.no-external";
import { expect, test } from "vitest";

import { attributeClean, eventClean, type Known } from "./clean";

const known: Known = {
  origin: "https://studio.test",
  pattern: (path) => path.replace(/^\/projects\/[^/]+\/datasets\/[^/]+$/, "/projects/$project/datasets/$node"),
  own: (text) => ["Save", 'Say "yes"'].includes(text),
};
const clean = (event: string, properties: Record<string, unknown>, more: Partial<CaptureResult> = {}) =>
  eventClean({ event, properties, uuid: "1", ...more } as CaptureResult, known);

test("a page is its pattern, wherever its address stands", () => {
  const page = "https://studio.test/projects/shop/datasets/customers?env=nina#rows";
  const { properties, $set_once } = clean(
    "$pageview",
    {
      $current_url: page,
      $pathname: "/projects/shop/datasets/customers",
      $referrer: "https://intranet.test/wiki/customers",
      $web_vitals_LCP_event: { value: 12, attribution: { url: page } },
      title: "customers · shop",
      $browser: "Safari",
    },
    { $set_once: { $initial_current_url: page } },
  );
  expect(properties).toEqual({
    $current_url: "https://studio.test/projects/$project/datasets/$node",
    $pathname: "/projects/$project/datasets/$node",
    $referrer: "https://intranet.test",
    $web_vitals_LCP_event: {
      value: 12,
      attribution: { url: "https://studio.test/projects/$project/datasets/$node" },
    },
    $browser: "Safari",
  });
  expect($set_once).toEqual({ $initial_current_url: "https://studio.test/projects/$project/datasets/$node" });
});

test("the clicks on pages of one kind are put together", () => {
  const address = (node: string) => `https://studio.test/projects/shop/datasets/${node}`;
  const { properties } = clean("$$heatmap", {
    $heatmap_data: { [address("a")]: [{ x: 1 }], [address("b")]: [{ x: 2 }] },
  });
  expect(properties["$heatmap_data"]).toEqual({
    "https://studio.test/projects/$project/datasets/$node": [{ x: 1 }, { x: 2 }],
  });
});

test("a click keeps the text of a button of the Studio, and loses every other one", () => {
  const save = clean("$autocapture", {
    $el_text: "Save",
    $elements: [{ $el_text: "customers" }],
    $elements_chain: String.raw`button:text="Save"nth-child="2";a:text="Say \"no\" to customers"nth-child="1"`,
  });
  expect(save.properties).toEqual({
    $el_text: "Save",
    $elements_chain: 'button:text="Save"nth-child="2";a:nth-child="1"',
  });
  expect(clean("$autocapture", { $el_text: "customers" }).properties).toEqual({});
});

test("an error says what is wrong with the code, and quotes nothing", () => {
  const frame = { filename: "https://studio.test/static/studio/assets/App-1a2b.js", lineno: 1 };
  const thrown = [
    {
      type: "TypeError",
      value: "Cannot read properties of undefined (reading 'income')",
      stacktrace: { frames: [frame] },
    },
    { type: "SyntaxError", value: `Unexpected token 'n', "nina owes 42" is not valid JSON` },
    { type: "Error", value: "nina owes 42" },
    { type: "Error", value: "Minified React error #185; visit https://react.dev/errors/185?args[]=nina" },
  ];
  const list = clean("$exception", { $exception_list: thrown }).properties["$exception_list"] as typeof thrown;
  expect(list.map(({ value }) => value)).toEqual([
    "Cannot read properties of undefined (reading …)",
    "SyntaxError",
    "Error",
    "Minified React error #185",
  ]);
  expect(list[0]?.stacktrace?.frames).toEqual([frame]);
});

test("a recording is passed on as it was masked, and an answer to a survey as it was written", () => {
  const data = [{ type: 4, data: { href: "https://studio.test/projects/shop" } }];
  expect(clean("$snapshot", { $snapshot_data: data }).properties["$snapshot_data"]).toBe(data);
  expect(clean("survey sent", { $survey_response: "https://example.com/idea" }).properties).toEqual({
    $survey_response: "https://example.com/idea",
  });
});

test("a recording keeps the attributes that draw the page", () => {
  const svg = { tagName: "path", namespaceURI: "http://www.w3.org/2000/svg" } as Element;
  expect(attributeClean("class", "flex")).toBe("flex");
  expect(attributeClean("data-state", "open")).toBe("open");
  expect(attributeClean("d", "M0 0L1 1", svg)).toBe("M0 0L1 1");
  for (const name of ["title", "aria-label", "href", "src", "placeholder", "alt", "id", "data-id", "data-value"])
    expect(attributeClean(name, "customers")).toBe("");
  expect(attributeClean("data-id", "customers", svg)).toBe("");
});
