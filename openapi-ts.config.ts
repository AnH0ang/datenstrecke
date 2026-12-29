import { defineConfig } from "@hey-api/openapi-ts";

export default defineConfig({
  input: "./resources/openapi.yaml",
  output: "resources/js/shared/api/generated",
  plugins: ["@hey-api/client-fetch", "@hey-api/typescript", "@hey-api/sdk", "@tanstack/react-query"],
});
