import { createFileRoute } from "@tanstack/react-router";

import { dataAnswer } from "@/shared/source";

export const Route = createFileRoute("/docs/{$}.json")({ server: { handlers: { GET: dataAnswer } } });
