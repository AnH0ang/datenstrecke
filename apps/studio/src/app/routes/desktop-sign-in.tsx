import { createFileRoute, redirect } from "@tanstack/react-router";

import { DesktopSignInPage } from "@/pages/sign-in";
import { sessionGetOptions } from "@/shared/api";

const text = (value: unknown) => (typeof value === "string" ? value : "");

export const Route = createFileRoute("/desktop-sign-in")({
  validateSearch: (search): { challenge: string; state: string } => ({
    challenge: text(search.challenge),
    state: text(search.state),
  }),
  beforeLoad: async ({ context, location }) => {
    const session = await context.queryClient.ensureQueryData(sessionGetOptions());
    if (!session.user) throw redirect({ to: "/sign-in", search: { to: location.href } });
  },
  component: DesktopSignInPage,
});
