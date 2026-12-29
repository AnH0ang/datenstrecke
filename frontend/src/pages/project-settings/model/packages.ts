import { t } from "@lingui/core/macro";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef } from "react";
import { toast } from "sonner";

import { useEnvironment } from "@/entities/environment";
import {
  packageChangeGetOptions,
  type PackageListOutputChange as Change,
  type PackageListOutputPackages as Package,
  packageListOptions,
  type PackageStatus,
} from "@/shared/api";

export type { Change, Package };

/** What a worker does one after the other. */
export const STEPS: { status: PackageStatus; title: string }[] = [
  { status: "locking", title: t`Find versions that fit together` },
  { status: "installing", title: t`Install them on a worker` },
  { status: "saving", title: t`Commit pyproject.toml and uv.lock` },
];

/** Whether a step is over, is going on or comes later. */
export function stepState(change: Pick<Change, "status">, index: number): "done" | "now" | "later" {
  const at = STEPS.findIndex((step) => step.status === change.status);
  return index < at ? "done" : index === at ? "now" : "later";
}

/** What a change is about, such as "Adding tiny" or "tiny was not removed". */
export function changeTitle({ action, name, status }: Pick<Change, "action" | "name" | "status">, known: boolean) {
  const failed = status === "failed";
  if (action === "remove") return failed ? t`${name} was not removed` : t`Removing ${name}`;
  if (known) return failed ? t`${name} was not changed` : t`Changing ${name}`;
  return failed ? t`${name} was not added` : t`Adding ${name}`;
}

/** The packages of the branch, and the change that is going on or that was the last one. */
export function usePackages() {
  const { path, branch } = useEnvironment();
  const client = useQueryClient();
  const options = packageListOptions({ path, query: { ref: branch } });
  const list = useQuery(options);
  const latest = list.data?.change ?? undefined;
  const watched = useQuery({
    ...packageChangeGetOptions({ path: { ...path, change: latest?.id ?? "" } }),
    enabled: latest?.active ?? false,
    refetchInterval: ({ state }) => (state.data?.active === false ? false : 1000),
  });
  // The list says that a change is active until it is read again.
  const change = latest?.active && watched.data?.id === latest.id ? watched.data : latest;
  const ended = latest?.active && change?.active === false ? change : undefined;
  const told = useRef("");
  useEffect(() => {
    if (!ended || told.current === ended.id) return;
    told.current = ended.id;
    if (ended.status === "done")
      toast.success(
        !ended.commit
          ? t`Nothing to change: ${ended.name} is up to date`
          : ended.action === "remove"
            ? t`${ended.name} is removed from ${branch}`
            : t`${ended.name} is saved to ${branch}`,
      );
    // Both files are new, and with them what the steps can import.
    void client.invalidateQueries({ queryKey: options.queryKey });
    for (const id of ["fileGet", "fileList", "flowFileList", "branchList", "commitList", "stepList"])
      void client.invalidateQueries({ queryKey: [{ _id: id }] });
    void client.invalidateQueries({ queryKey: ["check", path.project] });
  }, [ended, branch, client, options.queryKey, path.project]);
  return { list, change, refresh: () => client.invalidateQueries({ queryKey: options.queryKey }) };
}
