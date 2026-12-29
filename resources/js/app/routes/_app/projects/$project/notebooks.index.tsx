import { createFileRoute } from "@tanstack/react-router";

import { NotebookListPage } from "@/pages/notebook-list";

export const Route = createFileRoute("/_app/projects/$project/notebooks/")({ component: NotebookListPage });
