import { createFileRoute } from "@tanstack/react-router";

import { ConnectionsSettings } from "@/pages/project-settings";

export const Route = createFileRoute("/_app/projects/$project/settings/connections")({
  component: ConnectionsSettings,
});
