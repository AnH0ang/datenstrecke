import { createFileRoute } from "@tanstack/react-router";

import { SharedConnectionsPage } from "@/pages/instance";

export const Route = createFileRoute("/_app/connections")({ component: SharedConnectionsPage });
