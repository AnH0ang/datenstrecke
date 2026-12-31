import config from "@datenstrecke/config/oxfmt";
import { defineConfig } from "oxfmt";

// The pages stay as they are written: a Markdown formatter would break the notes and the tabs.
export default defineConfig({ ...config, ignorePatterns: ["content/**", "src/app/routeTree.gen.ts"] });
