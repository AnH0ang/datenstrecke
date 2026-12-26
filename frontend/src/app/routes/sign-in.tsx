import { createFileRoute, redirect } from "@tanstack/react-router";

import { SignInPage } from "@/pages/sign-in";
import { sessionGetOptions } from "@/shared/api";

export const Route = createFileRoute("/sign-in")({
  validateSearch: (search): { to?: string } =>
    typeof search.to === "string" && search.to.startsWith("/") && !search.to.startsWith("//") ? { to: search.to } : {},
  beforeLoad: async ({ context, search }) => {
    const session = await context.queryClient.ensureQueryData(sessionGetOptions());
    if (session.user) throw redirect({ href: search.to ?? "/" });
  },
  component: SignInPage,
});
