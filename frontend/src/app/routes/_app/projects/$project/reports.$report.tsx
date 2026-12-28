import { createFileRoute } from "@tanstack/react-router";

import { ReportDetailPage, type ReportSearch } from "@/pages/reports/report-detail";

export const Route = createFileRoute("/_app/projects/$project/reports/$report")({
  validateSearch: (search): ReportSearch => (search.edit === true ? { edit: true } : {}),
  component: ReportDetailPage,
});
