import { createFileRoute, redirect } from "@tanstack/react-router";

import { SignUpPage } from "@/pages/sign-in";
import { sessionGetOptions } from "@/shared/api";

export const Route = createFileRoute("/sign-up")({
  beforeLoad: async ({ context }) => {
    const session = await context.queryClient.ensureQueryData(sessionGetOptions());
    if (session.user || !session.sign_up) throw redirect({ to: "/" });
  },
  component: SignUpPage,
});
