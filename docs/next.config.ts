import { createMDX } from "fumadocs-mdx/next";
import type { NextConfig } from "next";

import { basePath } from "./lib/site";

const config: NextConfig = {
  output: "export",
  basePath,
  // GitHub Pages serves a folder with an index.html, and redirects to the address with the slash.
  trailingSlash: true,
  // There is no server that could resize pictures.
  images: { unoptimized: true },
  // Otherwise `next dev` writes instructions for AI agents to AGENTS.md.
  agentRules: false,
  experimental: { agentUpgrade: false },
};

export default createMDX()(config);
