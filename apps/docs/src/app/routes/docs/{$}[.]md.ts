import { createFileRoute } from "@tanstack/react-router";

import { textAnswer } from "@/shared/source";

export const Route = createFileRoute("/docs/{$}.md")({ server: { handlers: { GET: textAnswer } } });
