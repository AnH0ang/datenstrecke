import { createFileRoute, redirect } from "@tanstack/react-router";

import { sessionGetOptions } from "@/shared/api";
import { AppShell } from "@/widgets/app-shell";
import { CommandBar } from "@/widgets/command-bar";

export const Route = createFileRoute("/_app")({
  beforeLoad: async ({ context, location }) => {
    const session = await context.queryClient.ensureQueryData(sessionGetOptions());
    if (!session.user) throw redirect({ to: "/sign-in", search: location.href === "/" ? {} : { to: location.href } });
  },
  component: () => (
    <AppShell>
      <CommandBar />
    </AppShell>
  ),
});
