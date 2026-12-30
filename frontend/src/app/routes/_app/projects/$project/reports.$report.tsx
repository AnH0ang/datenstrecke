import { createFileRoute } from "@tanstack/react-router";

import { ReportDetailPage, reportSearchRead } from "@/pages/reports/report-detail";

export const Route = createFileRoute("/_app/projects/$project/reports/$report")({
  validateSearch: reportSearchRead,
  component: ReportDetailPage,
});
