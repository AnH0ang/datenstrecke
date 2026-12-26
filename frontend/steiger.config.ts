import fsd from "@feature-sliced/steiger-plugin";
import { defineConfig } from "steiger";

export default defineConfig([
  ...fsd.configs.recommended,
  // The generated client and route tree, and the files that the shadcn CLI writes.
  { ignores: ["**/generated/**", "**/routeTree.gen.ts", "**/shared/ui/**", "**/shared/lib/hooks/**"] },
]);
