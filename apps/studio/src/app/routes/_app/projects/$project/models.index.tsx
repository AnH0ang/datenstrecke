import { createFileRoute } from "@tanstack/react-router";

import { ModelListPage } from "@/pages/model-list";

export const Route = createFileRoute("/_app/projects/$project/models/")({ component: ModelListPage });
