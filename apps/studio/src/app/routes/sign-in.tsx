import { createFileRoute, redirect } from "@tanstack/react-router";

import { SignInPage } from "@/pages/sign-in";
import { sessionGetOptions } from "@/shared/api";

export const Route = createFileRoute("/sign-in")({
  // The router keeps a value that is left out, so an address of another site is overwritten.
  validateSearch: (search): { to?: string | undefined; refused?: boolean | "second-factor"; changed?: boolean } => ({
    ...search,
    to: typeof search.to === "string" && /^\/(?!\s*[/\\])/.test(search.to) ? search.to : undefined,
  }),
  beforeLoad: async ({ context, search }) => {
    const session = await context.queryClient.ensureQueryData(sessionGetOptions());
    if (session.user) throw redirect({ href: search.to ?? "/" });
  },
  component: SignInPage,
});
