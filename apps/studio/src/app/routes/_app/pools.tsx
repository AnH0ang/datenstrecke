import { createFileRoute } from "@tanstack/react-router";

import { PoolsPage } from "@/pages/instance";

export const Route = createFileRoute("/_app/pools")({ component: PoolsPage });
