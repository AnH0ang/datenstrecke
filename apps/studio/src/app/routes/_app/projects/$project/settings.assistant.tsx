import { createFileRoute } from "@tanstack/react-router";

import { AssistantSettings } from "@/pages/project-settings";

export const Route = createFileRoute("/_app/projects/$project/settings/assistant")({ component: AssistantSettings });
