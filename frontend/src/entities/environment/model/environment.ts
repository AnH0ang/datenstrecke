import { t } from "@lingui/core/macro";
import { useParams, useSearch } from "@tanstack/react-router";

import { useAllowed } from "@/entities/session/@x/environment";

export const branchOf = (env: string) => (env === "prod" ? "main" : env);
export const environmentOf = (branch: string) => (branch === "main" ? "prod" : branch);

/** The project and the branch of an address, as the open flow document names them. */
export const branchKey = ({ params, search }: { params: { project?: string }; search: { env?: string } }) =>
  `${params.project ?? ""}@${branchOf(search.env ?? "prod")}`;

/** The one switch that sets the context of every project page: the branch, and with it the environment. */
export function useEnvironment() {
  const { project = "" } = useParams({ strict: false }) as { project?: string };
  const { env = "prod" } = useSearch({ strict: false }) as { env?: string };
  const allowed = useAllowed(project, env);
  const branch = branchOf(env);
  const isMain = branch === "main";
  const locked = isMain ? t`main is read-only. Edit on a branch` : allowed("flow:write");
  return { project, env, branch, isMain, allowed, locked, path: { project }, query: { env } };
}
