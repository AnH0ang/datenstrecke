import { createFileRoute } from "@tanstack/react-router";
import { generateOGImage } from "fumadocs-ui/og/takumi";

import { source } from "@/shared/source";

export const Route = createFileRoute("/og/docs/$")({
  server: {
    handlers: {
      GET: ({ params }) => {
        const page = source.getPage((params._splat ?? "").split("/").filter(Boolean).slice(0, -1));
        if (!page) return new Response(null, { status: 404 });
        const { title, description } = page.data;
        return generateOGImage({ title, description, site: "datenstrecke", format: "webp" });
      },
    },
  },
});
