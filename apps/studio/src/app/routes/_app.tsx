import { createFileRoute, redirect } from "@tanstack/react-router";

import { GuideTour } from "@/features/guide";
import { UsageTracking } from "@/features/usage-consent";
import { sessionGetOptions } from "@/shared/api";
import { AppShell, RunNotice } from "@/widgets/app-shell";
import { CommandBar } from "@/widgets/command-bar";

/** The address that somebody has opened before the sign-in. */
const BEHIND = "opened";

export const Route = createFileRoute("/_app")({
  beforeLoad: async ({ context, location }) => {
    const session = await context.queryClient.ensureQueryData(sessionGetOptions());
    const [to = "/", hash] = location.href.split("#");
    if (!session.user) {
      // A browser keeps what is behind the # to itself, but a sign-in sends the address to the server. So it waits here.
      if (hash) sessionStorage.setItem(BEHIND, location.href);
      throw redirect({ to: "/sign-in", search: to === "/" ? {} : { to } });
    }
    const whole = sessionStorage.getItem(BEHIND);
    sessionStorage.removeItem(BEHIND);
    if (whole?.split("#")[0] === to) throw redirect({ href: whole, replace: true });
  },
  component: () => (
    <AppShell>
      <CommandBar />
      <RunNotice />
      <GuideTour />
      <UsageTracking />
    </AppShell>
  ),
});
