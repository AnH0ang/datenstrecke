import { createFileRoute } from "@tanstack/react-router";

import { ChangesPage } from "@/pages/changes";

export const Route = createFileRoute("/_app/projects/$project/changes")({ component: ChangesPage });
