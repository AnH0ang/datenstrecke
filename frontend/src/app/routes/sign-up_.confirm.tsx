import { createFileRoute } from "@tanstack/react-router";

import { SignUpConfirmPage } from "@/pages/sign-in";

export const Route = createFileRoute("/sign-up_/confirm")({ component: SignUpConfirmPage });
