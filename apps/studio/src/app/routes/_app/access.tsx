import { createFileRoute } from "@tanstack/react-router";

import { AccessPage } from "@/pages/instance";

export const Route = createFileRoute("/_app/access")({ component: AccessPage });
