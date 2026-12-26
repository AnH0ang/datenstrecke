import { createFileRoute, redirect } from "@tanstack/react-router";

import { signInSearch, SignUpPage } from "@/pages/sign-in";
import { sessionGetOptions } from "@/shared/api";

export const Route = createFileRoute("/sign-up")({
  validateSearch: signInSearch,
  beforeLoad: async ({ context, search }) => {
    const session = await context.queryClient.ensureQueryData(sessionGetOptions());
    if (session.user) throw redirect({ href: search.to ?? "/" });
    // Next to an identity provider, or without passwords, nobody signs up here.
    if (!session.sign_up) throw redirect({ to: "/sign-in", search });
  },
  component: SignUpPage,
});
