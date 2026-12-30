import { i18n } from "@lingui/core";
import { expect, test, vi } from "vitest";

test.each([
  ["es", "A las 03:00, el día 1 del mes"],
  ["vi", "Vào 03:00, vào ngày 1 trong tháng"],
])("a schedule is put into words in %s", async (locale, words) => {
  i18n.loadAndActivate({ locale, messages: {} });
  // The language is read once, while the module loads.
  vi.resetModules();
  const { inWords } = await import("./schedule");
  expect(inWords("0 3 1 * *")).toBe(words);
});
