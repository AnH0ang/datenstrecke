import { createFileRoute } from "@tanstack/react-router";

import { OrganizationPage } from "@/pages/instance";

export const Route = createFileRoute("/_app/organizations/$organization")({ component: OrganizationPage });
