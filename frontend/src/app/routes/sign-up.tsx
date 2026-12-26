import { createFileRoute, redirect } from "@tanstack/react-router";

import { nextSearch, SignUpPage } from "@/pages/sign-in";
import { sessionGetOptions } from "@/shared/api";

export const Route = createFileRoute("/sign-up")({
  validateSearch: nextSearch,
  beforeLoad: async ({ context, search }) => {
    const session = await context.queryClient.ensureQueryData(sessionGetOptions());
    if (session.user) throw redirect({ href: search.to ?? "/" });
    // Without passwords, the identity provider makes the accounts.
    if (!session.password_sign_in) throw redirect({ to: "/sign-in", search });
  },
  component: SignUpPage,
});
