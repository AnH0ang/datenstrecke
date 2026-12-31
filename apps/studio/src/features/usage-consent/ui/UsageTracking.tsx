import { useRouter } from "@tanstack/react-router";
import { useEffect } from "react";

import { useSession } from "@/entities/session";
import { usageStart, usageStop } from "@/shared/usage";

import { UsageNotice } from "./UsageNotice";

/** Asks once whether usage data may go to PostHog, and does what the person has answered. It is mounted once. */
export function UsageTracking() {
  const { data: session } = useSession();
  const router = useRouter();
  const { posthog, user } = session ?? {};
  useEffect(() => {
    if (!posthog || !user) return;
    if (user.usage_allowed)
      void usageStart(posthog, user, (path) => router.getMatchedRoutes(path)[0].at(-1)?.fullPath ?? "/");
    // Only a new page is free of the code of PostHog.
    else if (usageStop(posthog)) window.location.reload();
  }, [posthog, user, router]);
  return posthog && user?.usage_allowed === null ? <UsageNotice /> : null;
}
