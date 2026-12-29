import fsd from "@feature-sliced/steiger-plugin";
import { defineConfig } from "steiger";

export default defineConfig([
  ...fsd.configs.recommended,
  // The generated client and route tree, and the files that the shadcn CLI writes.
  // Only the flow editor shows it, but it is a subject of its own, and too large for one more part of that page.
  { files: ["./resources/js/widgets/assistant/**"], rules: { "fsd/insignificant-slice": "off" } },
  { ignores: ["**/generated/**", "**/routeTree.gen.ts", "**/shared/ui/**", "**/shared/lib/hooks/**"] },
]);
