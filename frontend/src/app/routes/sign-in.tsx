import { createFileRoute, redirect } from "@tanstack/react-router";

import { nextSearch, SignInPage } from "@/pages/sign-in";
import { sessionGetOptions } from "@/shared/api";

export const Route = createFileRoute("/sign-in")({
  validateSearch: nextSearch,
  beforeLoad: async ({ context, search }) => {
    const session = await context.queryClient.ensureQueryData(sessionGetOptions());
    if (session.user) throw redirect({ href: search.to ?? "/" });
  },
  component: SignInPage,
});
