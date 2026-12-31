import { plural, t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { MoreHorizontalIcon, PencilIcon, PlugIcon, PlugZapIcon, PlusIcon, Trash2Icon, UploadIcon } from "lucide-react";
import { useRef, useState } from "react";
import { toast } from "sonner";

import { useEnvironment } from "@/entities/environment";
import {
  type Connection,
  connectionDeleteMutation,
  connectionListOptions,
  connectionSet,
  connectionTest,
  connectionTestMutation,
  errorText,
  lentConnectionListOptions,
  uploadCreateMutation,
  uploadDeleteMutation,
  uploadListOptions,
} from "@/shared/api";
import { ActionButton, Confirm, EmptyState, IconButton, Loaded, Name, Page, PageHeader } from "@/shared/kit";
import { bytes } from "@/shared/lib/format";
import { Button } from "@datenstrecke/ui/components/button";
import {
  Card,
  CardAction,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@datenstrecke/ui/components/card";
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
  sideOf,
  useShapes,
} from "@/widgets/connection-form";

export function ConnectionsSettings() {
  const { path, allowed } = useEnvironment();
  const client = useQueryClient();
  const options = connectionListOptions({ path });
  const connections = useQuery(options);
  const shapes = useShapes();
  const { data: lent } = useQuery({
    ...lentConnectionListOptions({ path }),
    enabled: !allowed("connection:read"),
  });
  const [draft, setDraft] = useState<ConnectionDraft | null>(null);
  const [deleting, setDeleting] = useState<Connection | null>(null);
  const refresh = () => client.invalidateQueries({ queryKey: options.queryKey });
  const failed = (error: unknown) => toast.error(errorText(error));
  const test = useMutation({
    ...connectionTestMutation(),
    onSuccess: ({ ok, error, entries }, { path: { name }, body }) => {
      if (ok)
        toast.success(t`${name} works in ${body.kind}`, {
          // A web service never has a list of what it holds.
          description: entries
            ? plural(entries, { one: "# entry at its root", other: "# entries at its root" })
            : t`It answers, and has nothing to list`,
        });
      else toast.error(t`${name} does not work in ${body.kind}`, { description: error });
      void refresh();
    },
    onError: failed,
  });
  const remove = useMutation({ ...connectionDeleteMutation(), onSuccess: () => void refresh(), onError: failed });
  const blocked = allowed("connection:write");
  const open = (connection?: Connection) =>
    setDraft({
      ...FRESH,
      known: connection !== undefined,
      ...(connection && {
        name: connection.name,
        description: connection.description,
        prod: sideOf(connection.bindings, "prod"),
        dev: sideOf(connection.bindings, "dev"),
      }),
    });
  const add = (
    <ActionButton blocked={blocked} onClick={() => open()}>
      <PlusIcon /> <Trans>Add connection</Trans>
    </ActionButton>
  );
  return (
    <Page>
      <PageHeader
        title={t`Connections`}
        description={t`Where data lives. Flows use a connection by name, and each name has one binding for prod and one for branches.`}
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
                      <TableCell className="max-w-44 truncate font-mono text-xs" title={connection.used_by.join(", ")}>
                        {connection.used_by.join(", ") || (
                          <span className="font-sans text-muted-foreground">
                            <Trans>Nothing on main</Trans>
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
                            <DropdownMenuItem disabled={Boolean(blocked)} onSelect={() => open(connection)}>
                              <PencilIcon /> <Trans>Edit</Trans>
                            </DropdownMenuItem>
                            {connection.bindings.map((binding) => (
                              <DropdownMenuItem
                                key={binding.kind}
                                disabled={Boolean(blocked) || test.isPending}
                                onSelect={() =>
                                  test.mutate({
                                    path: { ...path, name: connection.name },
                                    body: { kind: binding.kind as "prod" | "dev" },
                                  })
                                }
                              >
                                <PlugZapIcon /> <Trans>Test in {binding.kind}</Trans>
                              </DropdownMenuItem>
                            ))}
                            <DropdownMenuItem
                              variant="destructive"
                              disabled={Boolean(blocked)}
                              onSelect={() => setDeleting(connection)}
                            >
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
            <EmptyState icon={PlugIcon} title={t`No connections yet`} action={add}>
              <Trans>
                Connect a bucket, a database, a warehouse or a web service. Uploaded files need no connection.
              </Trans>
            </EmptyState>
          )
        }
      </Loaded>
      <Uploads />
      <Sheet open={draft !== null} onOpenChange={(next) => !next && setDraft(null)}>
        <SheetContent className="sm:max-w-120">
          {draft && (
            <ConnectionForm
              draft={draft}
              shapes={shapes}
              lent={lent?.connections ?? []}
              about={t`Stored on the server and used at once. Flow files refer to it by name only.`}
              onSave={async ({ name, description, prod, dev }) => {
                const body = { description, prod: bindingOf(prod), dev: bindingOf(dev) };
                const { data } = await connectionSet({ path: { ...path, name }, body, throwOnError: true });
                void refresh();
                return data;
              }}
              onTest={async (name, kind) => {
                const { data } = await connectionTest({ path: { ...path, name }, body: { kind }, throwOnError: true });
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
        title={t`Delete the connection ${deleting?.name ?? ""}?`}
        description={
          deleting?.used_by.length
            ? t`These datasets on main live in it, and their builds will fail: ${deleting.used_by.join(", ")}. Its secrets are deleted as well.`
            : t`No dataset on main lives in it. Its secrets are deleted as well.`
        }
        action={t`Delete`}
        destructive
        onConfirm={() => deleting && remove.mutate({ path: { ...path, name: deleting.name } })}
      />
    </Page>
  );
}

function Uploads() {
  const { path, allowed } = useEnvironment();
  const client = useQueryClient();
  const options = uploadListOptions({ path });
  const { data } = useQuery(options);
  const field = useRef<HTMLInputElement>(null);
  const settings = {
    onSuccess: () => void client.invalidateQueries({ queryKey: options.queryKey }),
    onError: (error: unknown) => toast.error(errorText(error)),
  };
  const upload = useMutation({ ...uploadCreateMutation(), ...settings });
  const remove = useMutation({ ...uploadDeleteMutation(), ...settings });
  return (
    <Card className="gap-4 py-5">
      <CardHeader className="px-5">
        <CardTitle>
          <Trans>Uploaded files</Trans>
        </CardTitle>
        <CardDescription>
          <Trans>
            The built-in connection <Name>project</Name>, the same on every branch.
          </Trans>
        </CardDescription>
        <CardAction>
          <ActionButton
            size="sm"
            variant="outline"
            blocked={allowed("flow:write")}
            disabled={upload.isPending}
            onClick={() => field.current?.click()}
          >
            <UploadIcon /> <Trans>Upload</Trans>
          </ActionButton>
          <input
            ref={field}
            type="file"
            hidden
            onChange={(event) => {
              const file = event.target.files?.[0];
              if (file) upload.mutate({ path, body: { file } });
              event.target.value = "";
            }}
          />
        </CardAction>
      </CardHeader>
      <CardContent className="px-5">
        {data?.files.length ? (
          <ul className="divide-y divide-border/20 text-sm">
            {data.files.map((file) => (
              <li key={file.name} className="flex items-center gap-3 py-1.5">
                <span className="flex-1 truncate font-mono text-[0.8125rem]">{file.name}</span>
                <span className="text-muted-foreground tabular-nums">{bytes(file.size)}</span>
                <IconButton
                  label={t`Delete ${file.name}`}
                  blocked={allowed("connection:write")}
                  onClick={() => remove.mutate({ path, body: { name: file.name } })}
                >
                  <Trash2Icon />
                </IconButton>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-sm text-muted-foreground">
            <Trans>
              Nothing uploaded. Dropping a file on the canvas puts it here and adds a dataset that reads it.
            </Trans>
          </p>
        )}
      </CardContent>
    </Card>
  );
}
