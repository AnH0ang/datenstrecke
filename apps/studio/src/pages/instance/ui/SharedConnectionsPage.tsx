import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { MoreHorizontalIcon, PencilIcon, PlugZapIcon, PlusIcon, Trash2Icon, WaypointsIcon } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { useInstanceAllowed } from "@/entities/session";
import {
  errorText,
  projectListOptions,
  type SharedConnection,
  sharedConnectionDeleteMutation,
  sharedConnectionListOptions,
  sharedConnectionSet,
  sharedConnectionTest,
  sharedConnectionTestMutation,
} from "@/shared/api";
import { ActionButton, Confirm, EmptyState, Loaded, Page, PageHeader } from "@/shared/kit";
import { Button } from "@datenstrecke/ui/components/button";
import { Card } from "@datenstrecke/ui/components/card";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@datenstrecke/ui/components/dropdown-menu";
import { Sheet, SheetContent } from "@datenstrecke/ui/components/sheet";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@datenstrecke/ui/components/table";
import {
  BindingCell,
  bindingOf,
  type ConnectionDraft,
  ConnectionForm,
  FRESH,
  type Kind,
  sideOf,
  useShapes,
} from "@/widgets/connection-form";

const usersOf = (connection: SharedConnection | null) => [
  ...new Set(connection?.users.map((user) => user.project) ?? []),
];

/** Connections that several projects use, with their secrets in one place. */
export function SharedConnectionsPage() {
  const blocked = useInstanceAllowed()("instance:admin");
  const client = useQueryClient();
  const options = sharedConnectionListOptions();
  const connections = useQuery({ ...options, enabled: !blocked });
  const { data: projects } = useQuery(projectListOptions());
  const shapes = useShapes();
  const [draft, setDraft] = useState<ConnectionDraft | null>(null);
  const [deleting, setDeleting] = useState<SharedConnection | null>(null);
  const refresh = () => client.invalidateQueries({ queryKey: options.queryKey });
  const failed = (error: unknown) => toast.error(errorText(error));
  const test = useMutation({
    ...sharedConnectionTestMutation(),
    onSuccess: ({ ok, error }, { path: { name }, body }) => {
      if (ok) toast.success(t`${name} works in ${body.kind}`);
      else toast.error(t`${name} does not work in ${body.kind}`, { description: error });
      void refresh();
    },
    onError: failed,
  });
  const remove = useMutation({
    ...sharedConnectionDeleteMutation(),
    onSuccess: () => void refresh(),
    onError: failed,
  });
  const open = (connection?: SharedConnection) =>
    setDraft({
      ...FRESH,
      known: connection !== undefined,
      ...(connection && {
        name: connection.name,
        description: connection.description,
        everywhere: connection.everywhere,
        projects: connection.projects,
        prod: sideOf(connection.bindings, "prod"),
        dev: sideOf(connection.bindings, "dev"),
      }),
    });
  const add = (
    <ActionButton blocked={blocked} onClick={() => open()}>
      <PlusIcon /> <Trans>Add shared connection</Trans>
    </ActionButton>
  );
  return (
    <Page>
      <PageHeader
        title={t`Shared connections`}
        description={t`Kept here once for several projects, with their secrets. A project names one in its settings instead of holding credentials of its own.`}
        actions={add}
      />
      <Loaded query={connections}>
        {({ connections: all }) =>
          all.length ? (
            <Card className="overflow-hidden py-0">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>
                      <Trans>Name</Trans>
                    </TableHead>
                    <TableHead>prod</TableHead>
                    <TableHead>
                      <Trans>Branches</Trans>
                    </TableHead>
                    <TableHead>
                      <Trans>May use it</Trans>
                    </TableHead>
                    <TableHead>
                      <Trans>Used by</Trans>
                    </TableHead>
                    <TableHead className="w-12" />
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {all.map((connection) => (
                    <TableRow key={connection.name} className="h-14">
                      <TableCell>
                        <div className="font-mono text-[0.8125rem] font-bold">{connection.name}</div>
                        <div className="text-xs text-muted-foreground">{connection.description}</div>
                      </TableCell>
                      {(["prod", "dev"] as const).map((kind) => (
                        <TableCell key={kind}>
                          <BindingCell binding={connection.bindings.find((item) => item.kind === kind)} />
                        </TableCell>
                      ))}
                      <TableCell className="max-w-44 truncate text-xs" title={connection.projects.join(", ")}>
                        {connection.everywhere ? (
                          t`Every project`
                        ) : connection.projects.length ? (
                          <span className="font-mono">{connection.projects.join(", ")}</span>
                        ) : (
                          <span className="text-muted-foreground">
                            <Trans>No project yet</Trans>
                          </span>
                        )}
                      </TableCell>
                      <TableCell className="max-w-44 truncate font-mono text-xs" title={usersOf(connection).join(", ")}>
                        {usersOf(connection).join(", ") || (
                          <span className="font-sans text-muted-foreground">
                            <Trans>Nobody</Trans>
                          </span>
                        )}
                      </TableCell>
                      <TableCell>
                        <DropdownMenu>
                          <DropdownMenuTrigger asChild>
                            <Button variant="ghost" size="icon-sm" aria-label={t`Actions for ${connection.name}`}>
                              <MoreHorizontalIcon />
                            </Button>
                          </DropdownMenuTrigger>
                          <DropdownMenuContent align="end">
                            <DropdownMenuItem onSelect={() => open(connection)}>
                              <PencilIcon /> <Trans>Edit</Trans>
                            </DropdownMenuItem>
                            {connection.bindings.map(({ kind }) => (
                              <DropdownMenuItem
                                key={kind}
                                disabled={test.isPending}
                                onSelect={() =>
                                  test.mutate({ path: { name: connection.name }, body: { kind: kind as Kind } })
                                }
                              >
                                <PlugZapIcon /> <Trans>Test in {kind}</Trans>
                              </DropdownMenuItem>
                            ))}
                            <DropdownMenuItem variant="destructive" onSelect={() => setDeleting(connection)}>
                              <Trash2Icon /> <Trans>Delete</Trans>
                            </DropdownMenuItem>
                          </DropdownMenuContent>
                        </DropdownMenu>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </Card>
          ) : (
            <EmptyState icon={WaypointsIcon} title={t`No shared connections yet`} action={add}>
              <Trans>
                Add one when several projects read from the same database or bucket. A new password is then entered
                once.
              </Trans>
            </EmptyState>
          )
        }
      </Loaded>
      <Sheet open={draft !== null} onOpenChange={(next) => !next && setDraft(null)}>
        <SheetContent className="sm:max-w-120">
          {draft && (
            <ConnectionForm
              draft={draft}
              shapes={Object.fromEntries(Object.entries(shapes).filter(([type]) => type !== "local"))}
              projects={projects?.projects.map((project) => project.slug) ?? []}
              about={t`The projects see where it leads, and never its secrets. What it has for prod is only used in prod.`}
              onSave={async ({ name, description, everywhere, projects: lent, prod, dev }, anyway) => {
                const { data } = await sharedConnectionSet({
                  path: { name },
                  body: {
                    description,
                    everywhere,
                    projects: everywhere ? [] : lent,
                    prod: bindingOf(prod),
                    dev: bindingOf(dev),
                    despite_projects: anyway,
                  },
                  throwOnError: true,
                });
                void refresh();
                return data;
              }}
              onTest={async (name, kind) => {
                const { data } = await sharedConnectionTest({ path: { name }, body: { kind }, throwOnError: true });
                void refresh();
                return data;
              }}
              onClose={() => setDraft(null)}
            />
          )}
        </SheetContent>
      </Sheet>
      <Confirm
        open={deleting !== null}
        onOpenChange={() => setDeleting(null)}
        title={t`Delete the shared connection ${deleting?.name ?? ""}?`}
        description={
          usersOf(deleting).length
            ? t`These projects use it, and builds that need it will fail: ${usersOf(deleting).join(", ")}. Its secrets are deleted as well.`
            : t`No project uses it. Its secrets are deleted as well.`
        }
        action={t`Delete`}
        destructive
        onConfirm={() =>
          deleting &&
          remove.mutate({ path: { name: deleting.name }, body: { despite_projects: deleting.users.length > 0 } })
        }
      />
    </Page>
  );
}
