import { createFileRoute } from "@tanstack/react-router";

import { NotebookDetailPage } from "@/pages/notebook-detail";

export const Route = createFileRoute("/_app/projects/$project/notebooks/$session")({ component: NotebookDetailPage });
