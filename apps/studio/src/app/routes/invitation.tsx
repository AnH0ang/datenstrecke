import { createFileRoute } from "@tanstack/react-router";

import { InvitationPage } from "@/pages/sign-in";

export const Route = createFileRoute("/invitation")({ component: InvitationPage });
