import { createFileRoute } from "@tanstack/react-router";

import { textAnswer } from "@/shared/source";

export const Route = createFileRoute("/{$}.md")({ server: { handlers: { GET: textAnswer } } });
