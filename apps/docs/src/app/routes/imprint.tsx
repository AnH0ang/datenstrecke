import { createFileRoute } from "@tanstack/react-router";

import { legalHead, LegalPage, legalPreload } from "@/pages/legal";

export const Route = createFileRoute("/imprint")({
  loader: () => legalPreload("imprint"),
  head: () => legalHead("imprint"),
  component: () => <LegalPage name="imprint" />,
});
