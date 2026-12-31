import { createFileRoute } from "@tanstack/react-router";

import { dataAnswer } from "@/shared/source";

export const Route = createFileRoute("/{$}.json")({ server: { handlers: { GET: dataAnswer } } });
