import { createFileRoute } from "@tanstack/react-router";
import { DefaultNotFound } from "fumadocs-ui/layouts/home/not-found";

/** GitHub Pages shows this page for every unknown address. */
export const Route = createFileRoute("/404")({ component: DefaultNotFound });
