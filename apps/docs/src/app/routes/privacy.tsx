import { createFileRoute } from "@tanstack/react-router";

import { legalHead, LegalPage, legalPreload } from "@/pages/legal";

export const Route = createFileRoute("/privacy")({
  loader: () => legalPreload("privacy"),
  head: () => legalHead("privacy"),
  component: () => <LegalPage name="privacy" />,
});
