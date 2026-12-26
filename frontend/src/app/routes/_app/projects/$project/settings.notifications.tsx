import { createFileRoute } from "@tanstack/react-router";

import { NotificationsSettings } from "@/pages/project-settings";

export const Route = createFileRoute("/_app/projects/$project/settings/notifications")({
  component: NotificationsSettings,
});
