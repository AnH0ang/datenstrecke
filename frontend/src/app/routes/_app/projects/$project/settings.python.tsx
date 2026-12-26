import { createFileRoute } from "@tanstack/react-router";

import { PythonSettings } from "@/pages/project-settings";

export const Route = createFileRoute("/_app/projects/$project/settings/python")({ component: PythonSettings });
