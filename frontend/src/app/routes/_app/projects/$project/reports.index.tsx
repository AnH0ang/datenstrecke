import { createFileRoute } from "@tanstack/react-router";

import { ReportListPage } from "@/pages/reports/report-list";

export const Route = createFileRoute("/_app/projects/$project/reports/")({ component: ReportListPage });
