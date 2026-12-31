import config from "@datenstrecke/config/oxfmt";
import { defineConfig } from "oxfmt";

export default defineConfig({ ...config, ignorePatterns: ["src/app/routeTree.gen.ts", "dist/**"] });
