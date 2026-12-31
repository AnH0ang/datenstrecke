import { plural, t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";
import { PlusIcon } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { useEnvironment } from "@/entities/environment";
import { useFlowDocument } from "@/entities/flow";
import { BranchCreate } from "@/features/branch-switch";
import { type Branch, branchDeleteMutation, branchListOptions, errorText } from "@/shared/api";
import { ActionButton, Ago, Confirm, Loaded, Page, PageHeader, StatusBadge } from "@/shared/kit";
import { bytes } from "@/shared/lib/format";
import { Button } from "@datenstrecke/ui/components/button";
import { Card } from "@datenstrecke/ui/components/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@datenstrecke/ui/components/table";

import { ReviewSettings } from "./ReviewSettings";

export function BranchesSettings() {
  const { path, project, branch: here, allowed } = useEnvironment();
  const client = useQueryClient();
  const navigate = useNavigate();
  const options = branchListOptions({ path });
  const branches = useQuery(options);
  const [creating, setCreating] = useState(false);
  const [deleting, setDeleting] = useState<Branch | null>(null);
  const blocked = allowed("flow:write");
  const remove = useMutation({
    ...branchDeleteMutation(),
    onSuccess: async (_, { body }) => {
      toast.success(t`${body.name} is deleted`);
      if (body.name === here) {
        useFlowDocument.getState().discard();
        await navigate({ to: ".", search: { env: "prod" }, ignoreBlocker: true });
      }
      await client.invalidateQueries({ queryKey: options.queryKey });
    },
    onError: (error) => toast.error(errorText(error)),
  });
  return (
    <Page>
      <PageHeader
        title={t`Branches`}
        description={t`Every branch has its own environment. It shares each snapshot that has the same fingerprint, so a branch costs only what it changes.`}
        actions={
          <ActionButton blocked={blocked} onClick={() => setCreating(true)}>
            <PlusIcon /> <Trans>Create branch</Trans>
          </ActionButton>
        }
      />
      <Loaded query={branches}>
        {({ branches: all }) => (
          <Card className="overflow-hidden py-0">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>
                    <Trans>Branch</Trans>
                  </TableHead>
                  <TableHead>
                    <Trans>Last commit</Trans>
                  </TableHead>
                  <TableHead>
                    <Trans>Against main</Trans>
                  </TableHead>
                  <TableHead>
                    <Trans>Last build</Trans>
                  </TableHead>
                  <TableHead className="text-right">
                    <Trans>Storage</Trans>
                  </TableHead>
                  <TableHead className="w-24" />
                </TableRow>
              </TableHeader>
              <TableBody>
                {all.map((branch) => (
                  <TableRow key={branch.name} className="h-14">
                    <TableCell>
                      <span className="flex items-center gap-2">
                        <span className="font-mono text-[0.8125rem] font-bold">{branch.name}</span>
                        {branch.protected && <StatusBadge tone="success">prod</StatusBadge>}
                      </span>
                    </TableCell>
                    <TableCell className="max-w-64">
                      <div className="truncate">{branch.commit.message.split("\n")[0]}</div>
                      <div className="text-xs text-muted-foreground">
                        {branch.commit.author}, <Ago at={branch.commit.created_at} />
                      </div>
                    </TableCell>
                    <TableCell className="text-muted-foreground">
                      {branch.protected
                        ? "–"
                        : [
                            branch.ahead ? t`${branch.ahead} ahead` : "",
                            branch.behind ? t`${branch.behind} behind` : "",
                          ]
                            .filter(Boolean)
                            .join(", ") || t`the same`}
                    </TableCell>
                    <TableCell className="text-muted-foreground">
                      <Ago at={branch.last_built_at} />
                    </TableCell>
                    <TableCell className="text-right tabular-nums">{bytes(branch.storage)}</TableCell>
                    <TableCell className="text-right">
                      {!branch.protected && (
                        <Button
                          size="sm"
                          variant="ghost"
                          disabled={Boolean(blocked)}
                          title={blocked}
                          onClick={() => setDeleting(branch)}
                        >
                          <Trans>Delete</Trans>
                        </Button>
                      )}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </Card>
        )}
      </Loaded>
      <ReviewSettings />
      <BranchCreate open={creating} onOpenChange={setCreating} />
      <Confirm
        open={deleting !== null}
        onOpenChange={() => setDeleting(null)}
        title={t`Delete ${deleting?.name ?? ""} and its environment?`}
        description={
          deleting?.ahead
            ? t`${plural(deleting.ahead, { one: "# commit", other: "# commits" })} on it are not published and are gone for good.`
            : t`Everything on it is published. Snapshots that nothing else uses are collected later.`
        }
        action={t`Delete branch`}
        destructive
        onConfirm={() => deleting && remove.mutate({ path: { project }, body: { name: deleting.name } })}
      />
    </Page>
  );
}
