import { t } from "@lingui/core/macro";
import { useQuery } from "@tanstack/react-query";

import { scopeListOptions, sessionGetOptions } from "@/shared/api";

export const useSession = () => useQuery({ ...sessionGetOptions(), staleTime: 60_000 });

/** Undefined when the caller holds the scope, and the reason to show when not. */
export type Allowed = (scope: string) => string | undefined;

const missing = (scope: string) => t`Missing scope ${scope}`;

/** What the caller may do in one environment of a project. The server decides, this only explains. */
export function useAllowed(project: string, env: string): Allowed {
  const { data } = useQuery({ ...scopeListOptions({ path: { project } }), staleTime: 60_000, enabled: project !== "" });
  const held = env === "prod" ? data?.prod : data?.dev;
  return (scope) => (!data || held?.includes(scope) ? undefined : missing(scope));
}

export function useInstanceAllowed(): Allowed {
  const { data } = useSession();
  return (scope) => (!data || data.instance_scopes.includes(scope) ? undefined : missing(scope));
}
