import { defineConfig } from "oxlint";

// The components come from shadcn, so only their Tailwind classes are checked.
export default defineConfig({
  plugins: [],
  categories: { correctness: "off" },
  jsPlugins: ["eslint-plugin-better-tailwindcss"],
  settings: { "better-tailwindcss": { entryPoint: "src/styles/index.css", rootFontSize: 16 } },
  rules: { "better-tailwindcss/enforce-canonical-classes": ["error", { collapse: false }] },
});
