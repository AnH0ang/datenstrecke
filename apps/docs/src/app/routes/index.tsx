import { createFileRoute } from "@tanstack/react-router";

import { HomePage } from "@/pages/home";
import { SITE, siteUrl } from "@/shared/config";
import { pictureAddress } from "@/shared/content";

const title = "datenstrecke: pipelines and models on a canvas, kept in git";
const description =
  "The open source, low-code studio for Polars pipelines and machine learning. Draw a flow in the browser or write it in YAML and Python, and run it on your own machines.";

export const Route = createFileRoute("/")({
  head: () => ({
    meta: [
      { title },
      { name: "description", content: description },
      { property: "og:title", content: title },
      { property: "og:description", content: description },
      { property: "og:image", content: SITE + siteUrl(pictureAddress([])) },
    ],
    links: [{ rel: "canonical", href: SITE + siteUrl("/") }],
  }),
  component: HomePage,
});
