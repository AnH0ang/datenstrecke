import config from "@datenstrecke/config/oxlint";
import { defineConfig } from "oxlint";

export default defineConfig({
  extends: [config],
  ignorePatterns: ["dist/**"],
  settings: { "better-tailwindcss": { entryPoint: "src/renderer/styles.css", rootFontSize: 16 } },
});
