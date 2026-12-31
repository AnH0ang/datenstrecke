import { createFileRoute } from "@tanstack/react-router";
import { NotFound } from "@/shared/ui";

/** GitHub Pages shows this page for every unknown address. */
export const Route = createFileRoute("/404")({ component: NotFound });
