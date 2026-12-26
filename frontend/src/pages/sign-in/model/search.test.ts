import { expect, test } from "vitest";

import { signInSearch } from "./search";

/** What the router makes of an address: the raw values, with the checked ones on top. */
const found = (raw: Record<string, unknown>) => ({ ...raw, ...signInSearch(raw) });

test("an address of the Studio is kept", () => {
  for (const to of ["/", "/inbox", "/projects/shop?env=prod&flow=flows/a.yaml#x", "/a?next=//b"]) {
    expect(found({ to }).to).toBe(to);
  }
});

test("an address elsewhere is dropped", () => {
  for (const to of [
    "//evil.example",
    "/\\evil.example",
    "/\t/evil.example",
    "https://evil.example",
    "javascript:0",
    "x",
    1,
  ]) {
    expect(found({ to }).to).toBeUndefined();
  }
});
