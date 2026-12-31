import config from "@datenstrecke/config/steiger";
import { defineConfig } from "steiger";

export default defineConfig([
  ...config,
  // Only the flow editor shows it, but it is a subject of its own, and too large for one more part of that page.
  { files: ["./src/widgets/assistant/**"], rules: { "fsd/insignificant-slice": "off" } },
]);
