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
import { bytes, plural } from "@/shared/lib/format";
import { Button } from "@/shared/ui/button";
import { Card } from "@/shared/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/shared/ui/table";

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
      toast.success(`${body.name} is deleted`);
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
        title="Branches"
        description="Every branch has its own environment. It shares each snapshot that has the same fingerprint, so a branch costs only what it changes."
        actions={
          <ActionButton blocked={blocked} onClick={() => setCreating(true)}>
            <PlusIcon /> Create branch
          </ActionButton>
        }
      />
      <Loaded query={branches}>
        {({ branches: all }) => (
          <Card className="overflow-hidden py-0">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Branch</TableHead>
                  <TableHead>Last commit</TableHead>
                  <TableHead>Against main</TableHead>
                  <TableHead>Last build</TableHead>
                  <TableHead className="text-right">Storage</TableHead>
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
                        : [branch.ahead ? `${branch.ahead} ahead` : "", branch.behind ? `${branch.behind} behind` : ""]
                            .filter(Boolean)
                            .join(", ") || "the same"}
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
                          Delete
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
        title={`Delete ${deleting?.name ?? ""} and its environment?`}
        description={
          deleting?.ahead
            ? `${plural(deleting.ahead, "commit")} on it are not published and are gone for good.`
            : "Everything on it is published. Snapshots that nothing else uses are collected later."
        }
        action="Delete branch"
        destructive
        onConfirm={() => deleting && remove.mutate({ path: { project }, body: { name: deleting.name } })}
      />
    </Page>
  );
}
