import config from "@datenstrecke/config/oxlint";
import { defineConfig } from "oxlint";

export default defineConfig({
  extends: [config],
  ignorePatterns: ["src/app/routeTree.gen.ts", "dist/**"],
  settings: { "better-tailwindcss": { entryPoint: "src/app/styles.css", rootFontSize: 16 } },
  rules: {
    // The op `case` has a field `then`. It is never a function, so nothing waits for it.
    "unicorn/no-thenable": "off",
    // `?worker` imports get their default export from Vite.
    "import/default": "off",
  },
});
