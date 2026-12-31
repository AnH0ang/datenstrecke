import { createFileRoute } from "@tanstack/react-router";

import { OrganizationListPage } from "@/pages/instance";

export const Route = createFileRoute("/_app/organizations/")({ component: OrganizationListPage });
