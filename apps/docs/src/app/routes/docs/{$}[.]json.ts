import { createFileRoute } from "@tanstack/react-router";

import { dataAnswer } from "@/pages/doc";

export const Route = createFileRoute("/docs/{$}.json")({ server: { handlers: { GET: dataAnswer } } });
