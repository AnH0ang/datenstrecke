import { existsSync } from "node:fs";

import { expect, test } from "vitest";

import { INSTANCE, PERSONAL, PROJECT, SETTINGS } from "./navigation";

const entries = [...PROJECT, ...SETTINGS, ...INSTANCE, ...PERSONAL].flatMap((group) => group.entries);

test.each(entries)("the help for $title is a page of the documentation", ({ docs }) => {
  expect(["md", "mdx"].some((type) => existsSync(`../docs/content/docs/${docs}.${type}`))).toBe(true);
});
