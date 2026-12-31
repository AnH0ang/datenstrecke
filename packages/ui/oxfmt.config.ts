import config from "@datenstrecke/config/oxfmt";
import { defineConfig } from "oxfmt";

// The components and hooks come from shadcn, and stay as they are written there.
export default defineConfig({ ...config, ignorePatterns: ["src/components/**", "src/hooks/**"] });
