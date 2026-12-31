import { createFileRoute } from "@tanstack/react-router";

import { schemaAnswer } from "@/shared/source";

export const Route = createFileRoute("/openapi.json")({ server: { handlers: { GET: schemaAnswer } } });
