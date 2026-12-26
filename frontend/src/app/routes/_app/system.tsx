import { createFileRoute } from "@tanstack/react-router";

import { SystemPage } from "@/pages/instance";

export const Route = createFileRoute("/_app/system")({ component: SystemPage });
