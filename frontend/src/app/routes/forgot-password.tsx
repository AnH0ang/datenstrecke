import { createFileRoute } from "@tanstack/react-router";

import { ForgotPasswordPage } from "@/pages/sign-in";

export const Route = createFileRoute("/forgot-password")({ component: ForgotPasswordPage });
