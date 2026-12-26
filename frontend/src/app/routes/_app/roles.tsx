import { createFileRoute } from "@tanstack/react-router";

import { RolesPage } from "@/pages/instance";

export const Route = createFileRoute("/_app/roles")({ component: RolesPage });
