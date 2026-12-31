import config from "@datenstrecke/config/oxlint";
import { defineConfig } from "oxlint";

export default defineConfig({
  extends: [config],
  ignorePatterns: ["src/app/routeTree.gen.ts", ".output/**"],
  settings: { "better-tailwindcss": { entryPoint: "src/app/styles.css", rootFontSize: 16 } },
});
