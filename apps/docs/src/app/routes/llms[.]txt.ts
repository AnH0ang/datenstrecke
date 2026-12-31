import { createFileRoute } from "@tanstack/react-router";

import { textAnswer } from "@/shared/source";

export const Route = createFileRoute("/llms.txt")({ server: { handlers: { GET: textAnswer } } });
