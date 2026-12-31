import { createFileRoute } from "@tanstack/react-router";
import { DefaultNotFound } from "fumadocs-ui/layouts/home/not-found";

import { movedAnswer } from "@/pages/moved";

/** The addresses from before `/docs`. In the browser, only an unknown address comes here. */
export const Route = createFileRoute("/$")({
  server: { handlers: { GET: movedAnswer } },
  component: DefaultNotFound,
});
