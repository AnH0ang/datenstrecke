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
import { Button } from "@/shared/ui/button";
import { Card, CardAction, CardContent, CardDescription, CardHeader, CardTitle } from "@/shared/ui/card";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/shared/ui/dropdown-menu";
import { Sheet, SheetContent } from "@/shared/ui/sheet";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/shared/ui/table";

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
        toast.success(`${name} works in ${body.kind}`, {
          // A web service never has a list of what it holds.
          description: entries
            ? `${entries} ${entries === 1 ? "entry" : "entries"} at its root`
            : "It answers, and has nothing to list",
        });
      else toast.error(`${name} does not work in ${body.kind}`, { description: error });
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
      <PlusIcon /> Add connection
    </ActionButton>
  );
  return (
    <Page>
      <PageHeader
        title="Connections"
        description="Where data lives. Flows use a connection by name, and each name has one binding for prod and one for branches."
        actions={add}
      />
      <Loaded query={connections}>
        {({ connections: all }) =>
          all.length ? (
            <Card className="overflow-hidden py-0">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Name</TableHead>
                    <TableHead>prod</TableHead>
                    <TableHead>Branches</TableHead>
                    <TableHead>Used by</TableHead>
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
                          <span className="font-sans text-muted-foreground">Nothing on main</span>
                        )}
                      </TableCell>
                      <TableCell>
                        <DropdownMenu>
                          <DropdownMenuTrigger asChild>
                            <Button variant="ghost" size="icon-sm" aria-label={`Actions for ${connection.name}`}>
                              <MoreHorizontalIcon />
                            </Button>
                          </DropdownMenuTrigger>
                          <DropdownMenuContent align="end">
                            <DropdownMenuItem disabled={Boolean(blocked)} onSelect={() => open(connection)}>
                              <PencilIcon /> Edit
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
                                <PlugZapIcon /> Test in {binding.kind}
                              </DropdownMenuItem>
                            ))}
                            <DropdownMenuItem
                              variant="destructive"
                              disabled={Boolean(blocked)}
                              onSelect={() => setDeleting(connection)}
                            >
                              <Trash2Icon /> Delete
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
            <EmptyState icon={PlugIcon} title="No connections yet" action={add}>
              Connect a bucket, a database, a warehouse or a web service. Uploaded files need no connection.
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
              about="Stored on the server and used at once. Flow files refer to it by name only."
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
        title={`Delete the connection ${deleting?.name ?? ""}?`}
        description={
          deleting?.used_by.length
            ? `These datasets on main live in it, and their builds will fail: ${deleting.used_by.join(", ")}. Its secrets are deleted as well.`
            : "No dataset on main lives in it. Its secrets are deleted as well."
        }
        action="Delete"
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
        <CardTitle>Uploaded files</CardTitle>
        <CardDescription>
          The built-in connection <Name>project</Name>, the same on every branch.
        </CardDescription>
        <CardAction>
          <ActionButton
            size="sm"
            variant="outline"
            blocked={allowed("flow:write")}
            disabled={upload.isPending}
            onClick={() => field.current?.click()}
          >
            <UploadIcon /> Upload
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
                  label={`Delete ${file.name}`}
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
            Nothing uploaded. Dropping a file on the canvas puts it here and adds a dataset that reads it.
          </p>
        )}
      </CardContent>
    </Card>
  );
}
