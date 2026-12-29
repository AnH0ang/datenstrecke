import { createFileRoute } from "@tanstack/react-router";

import { NewPasswordPage } from "@/pages/sign-in";

export const Route = createFileRoute("/new-password")({ component: NewPasswordPage });
