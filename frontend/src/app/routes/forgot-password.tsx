import { createFileRoute, redirect } from "@tanstack/react-router";

import { ForgotPasswordPage } from "@/pages/sign-in";
import { sessionGetOptions } from "@/shared/api";

export const Route = createFileRoute("/forgot-password")({
  beforeLoad: async ({ context }) => {
    const session = await context.queryClient.ensureQueryData(sessionGetOptions());
    if (!session.password_sign_in) throw redirect({ to: "/sign-in" });
  },
  component: ForgotPasswordPage,
});
