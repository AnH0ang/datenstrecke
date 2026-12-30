import { defineConfig } from "@lingui/cli";
import { formatter } from "@lingui/format-po";

export default defineConfig({
  sourceLocale: "en",
  locales: ["en", "de", "es", "vi"],
  catalogs: [{ path: "src/app/locales/{locale}", include: ["src"], exclude: ["**/*.test.*", "**/generated/**"] }],
  // Without the numbers, code that only moves does not change the catalogs.
  format: formatter({ lineNumbers: false }),
});
