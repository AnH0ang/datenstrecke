import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  CloudIcon,
  DatabaseIcon,
  FolderIcon,
  type LucideIcon,
  MoreHorizontalIcon,
  PlugIcon,
  PlusIcon,
  Trash2Icon,
  UploadIcon,
} from "lucide-react";
import { useRef, useState } from "react";
import { toast } from "sonner";

import { useEnvironment } from "@/entities/environment";
import {
  type BindingView,
  type Connection,
  connectionDeleteMutation,
  connectionListOptions,
  connectionSchemaGet,
  connectionSetMutation,
  connectionTestMutation,
  errorText,
  uploadCreateMutation,
  uploadDeleteMutation,
  uploadListOptions,
} from "@/shared/api";
import {
  ActionButton,
  Ago,
  Confirm,
  EmptyState,
  IconButton,
  Loaded,
  Page,
  PageHeader,
  StatusBadge,
} from "@/shared/kit";
import { bytes } from "@/shared/lib/format";
import { Badge } from "@/shared/ui/badge";
import { Button } from "@/shared/ui/button";
import { Card, CardAction, CardContent, CardDescription, CardHeader, CardTitle } from "@/shared/ui/card";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/shared/ui/dropdown-menu";
import { Field, FieldDescription, FieldError, FieldGroup, FieldLabel } from "@/shared/ui/field";
import { Input } from "@/shared/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/shared/ui/select";
import { Sheet, SheetContent, SheetDescription, SheetFooter, SheetHeader, SheetTitle } from "@/shared/ui/sheet";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/shared/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/shared/ui/tabs";
import { Textarea } from "@/shared/ui/textarea";

const TYPES: Record<string, { label: string; icon: LucideIcon }> = {
  local: { label: "Folder on the server", icon: FolderIcon },
  s3: { label: "Amazon S3 or compatible", icon: CloudIcon },
  gcs: { label: "Google Cloud Storage", icon: CloudIcon },
  azure: { label: "Azure Blob Storage", icon: CloudIcon },
  database: { label: "Database", icon: DatabaseIcon },
};
type Property = { description?: string; default?: unknown; writeOnly?: boolean; title?: string };
type Shapes = Record<string, { properties: Record<string, Property>; required?: string[] }>;
type Side = { bound: boolean; type: string; values: Record<string, string>; secrets: string[] };
type Draft = { known: boolean; name: string; description: string; prod: Side; dev: Side };

const UNBOUND: Side = { bound: false, type: "s3", values: {}, secrets: [] };
const placeOf = (binding: BindingView | undefined) => {
  if (!binding) return null;
  const config = binding.config as Record<string, string>;
  return config.bucket ?? config.container ?? config.url ?? (config.root ?? "").split("/").slice(-2).join("/");
};
const sideOf = (binding: BindingView | undefined): Side =>
  binding
    ? {
        bound: true,
        type: binding.type,
        values: Object.fromEntries(Object.entries(binding.config).map(([key, value]) => [key, String(value)])),
        secrets: binding.secrets,
      }
    : UNBOUND;

export function ConnectionsSettings() {
  const { path, allowed } = useEnvironment();
  const client = useQueryClient();
  const options = connectionListOptions({ path });
  const connections = useQuery(options);
  const { data: shapes } = useQuery({
    queryKey: ["schema", "connection"],
    queryFn: async () => {
      const { data } = await connectionSchemaGet({ throwOnError: true });
      const defs = Object.values((data as { $defs: Shapes }).$defs);
      return Object.fromEntries(
        defs.map((shape) => [String((shape.properties.type as { const?: string }).const), shape]),
      ) as Shapes;
    },
    staleTime: Number.POSITIVE_INFINITY,
  });
  const [draft, setDraft] = useState<Draft | null>(null);
  const [deleting, setDeleting] = useState<Connection | null>(null);
  const refresh = () => client.invalidateQueries({ queryKey: options.queryKey });
  const failed = (error: unknown) => toast.error(errorText(error));
  const save = useMutation({
    ...connectionSetMutation(),
    onSuccess: () => {
      toast.success("Saved. The next build uses it");
      setDraft(null);
      void refresh();
    },
  });
  const test = useMutation({
    ...connectionTestMutation(),
    onSuccess: ({ ok, error, entries }, { path: { name }, body }) => {
      if (ok)
        toast.success(`${name} works in ${body.kind}`, {
          description: `${entries} ${entries === 1 ? "entry" : "entries"} at its root`,
        });
      else toast.error(`${name} does not work in ${body.kind}`, { description: error });
      void refresh();
    },
    onError: failed,
  });
  const remove = useMutation({ ...connectionDeleteMutation(), onSuccess: () => void refresh(), onError: failed });
  const blocked = allowed("connection:write");
  const open = (connection?: Connection) => {
    save.reset();
    setDraft(
      connection
        ? {
            known: true,
            name: connection.name,
            description: connection.description,
            prod: sideOf(connection.bindings.find((item) => item.kind === "prod")),
            dev: sideOf(connection.bindings.find((item) => item.kind === "dev")),
          }
        : {
            known: false,
            name: "",
            description: "",
            prod: { ...UNBOUND, bound: true },
            dev: { ...UNBOUND, bound: true },
          },
    );
  };
  const body = (side: Side) =>
    side.bound
      ? { type: side.type, ...Object.fromEntries(Object.entries(side.values).filter(([, value]) => value !== "")) }
      : null;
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
                    <TableHead className="pl-5">Name</TableHead>
                    <TableHead>prod</TableHead>
                    <TableHead>Branches</TableHead>
                    <TableHead>Used by</TableHead>
                    <TableHead className="w-12" />
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {all.map((connection) => (
                    <TableRow key={connection.name} className="h-14">
                      <TableCell className="pl-5">
                        <div className="font-mono text-[13px] font-medium">{connection.name}</div>
                        <div className="text-xs text-muted-foreground">{connection.description}</div>
                      </TableCell>
                      {(["prod", "dev"] as const).map((kind) => {
                        const binding = connection.bindings.find((item) => item.kind === kind);
                        return (
                          <TableCell key={kind}>
                            {binding ? (
                              <>
                                <span className="flex items-center gap-2">
                                  <Badge variant="outline" className="font-normal">
                                    {binding.type}
                                  </Badge>
                                  <span className="max-w-48 truncate font-mono text-xs">{placeOf(binding)}</span>
                                </span>
                                {binding.tested_at && (
                                  <span
                                    className={`text-xs ${binding.test_error ? "text-destructive" : "text-muted-foreground"}`}
                                    title={binding.test_error}
                                  >
                                    {binding.test_error ? "Test failed" : "Tested"} <Ago at={binding.tested_at} />
                                  </span>
                                )}
                              </>
                            ) : (
                              <StatusBadge tone="neutral">Not bound</StatusBadge>
                            )}
                          </TableCell>
                        );
                      })}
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
                              Edit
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
                                Test in {binding.kind}
                              </DropdownMenuItem>
                            ))}
                            <DropdownMenuItem
                              variant="destructive"
                              disabled={Boolean(blocked)}
                              onSelect={() => setDeleting(connection)}
                            >
                              Delete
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
              Connect a bucket or a database. Uploaded files need no connection.
            </EmptyState>
          )
        }
      </Loaded>
      <Uploads />
      <Sheet open={draft !== null} onOpenChange={(next) => !next && setDraft(null)}>
        <SheetContent className="data-[side=right]:sm:max-w-[480px]">
          {draft && (
            <form
              className="flex h-full min-h-0 flex-col"
              onSubmit={(event) => {
                event.preventDefault();
                save.mutate({
                  path: { ...path, name: draft.name },
                  body: { description: draft.description, prod: body(draft.prod), dev: body(draft.dev) },
                });
              }}
            >
              <SheetHeader>
                <SheetTitle>
                  {draft.known ? (
                    <>
                      Edit <span className="font-mono">{draft.name}</span>
                    </>
                  ) : (
                    "Add a connection"
                  )}
                </SheetTitle>
                <SheetDescription>
                  Stored on the server and used at once. Flow files refer to it by name only.
                </SheetDescription>
              </SheetHeader>
              <FieldGroup className="min-h-0 flex-1 gap-5 overflow-auto px-8">
                <Field>
                  <FieldLabel htmlFor="connection-name">Name</FieldLabel>
                  <Input
                    id="connection-name"
                    required
                    pattern="[a-z][a-z0-9_\-]*"
                    disabled={draft.known}
                    value={draft.name}
                    onChange={(event) => setDraft({ ...draft, name: event.target.value })}
                    className="font-mono"
                    placeholder="lake"
                  />
                </Field>
                <Field>
                  <FieldLabel htmlFor="connection-about">Description</FieldLabel>
                  <Input
                    id="connection-about"
                    value={draft.description}
                    onChange={(event) => setDraft({ ...draft, description: event.target.value })}
                  />
                </Field>
                <Tabs defaultValue="prod">
                  <TabsList className="w-full">
                    <TabsTrigger value="prod">prod</TabsTrigger>
                    <TabsTrigger value="dev">Branches</TabsTrigger>
                  </TabsList>
                  {(["prod", "dev"] as const).map((kind) => (
                    <TabsContent key={kind} value={kind} className="pt-3">
                      <BindingFields
                        kind={kind}
                        side={draft[kind]}
                        shapes={shapes ?? {}}
                        onChange={(side) => setDraft({ ...draft, [kind]: side })}
                      />
                    </TabsContent>
                  ))}
                </Tabs>
                {save.isError && <FieldError>{errorText(save.error)}</FieldError>}
              </FieldGroup>
              <SheetFooter className="flex-row justify-end">
                <Button type="button" variant="outline" onClick={() => setDraft(null)}>
                  Cancel
                </Button>
                <Button type="submit" disabled={save.isPending}>
                  Save
                </Button>
              </SheetFooter>
            </form>
          )}
        </SheetContent>
      </Sheet>
      <Confirm
        open={deleting !== null}
        onOpenChange={() => setDeleting(null)}
        title={
          <>
            Delete the connection <span className="font-mono">{deleting?.name}</span>?
          </>
        }
        description={
          deleting?.used_by.length
            ? `These nodes on main use it and will fail: ${deleting.used_by.join(", ")}. Its secrets are deleted as well.`
            : "No node on main uses it. Its secrets are deleted as well."
        }
        action="Delete"
        destructive
        onConfirm={() => deleting && remove.mutate({ path: { ...path, name: deleting.name } })}
      />
    </Page>
  );
}

function BindingFields({
  kind,
  side,
  shapes,
  onChange,
}: {
  kind: "prod" | "dev";
  side: Side;
  shapes: Shapes;
  onChange: (side: Side) => void;
}) {
  if (!side.bound) {
    return (
      <div className="space-y-3 rounded-lg border border-dashed p-4 text-center text-sm text-muted-foreground">
        <p>{kind === "dev" ? "Without a binding here, no branch can write to it by accident." : "Not used in prod."}</p>
        <Button type="button" size="sm" variant="outline" onClick={() => onChange({ ...side, bound: true })}>
          Bind it {kind === "dev" ? "for branches" : "in prod"}
        </Button>
      </div>
    );
  }
  const shape = shapes[side.type];
  const fields = Object.entries(shape?.properties ?? {}).filter(([name]) => name !== "type");
  return (
    <FieldGroup className="gap-4">
      <Field>
        <FieldLabel>Type</FieldLabel>
        <Select value={side.type} onValueChange={(type) => onChange({ ...side, type, values: {}, secrets: [] })}>
          <SelectTrigger aria-label="Type">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {Object.keys(shapes).map((type) => {
              const { label, icon: Icon } = TYPES[type] ?? { label: type, icon: PlugIcon };
              return (
                <SelectItem key={type} value={type}>
                  <Icon /> {label}
                </SelectItem>
              );
            })}
          </SelectContent>
        </Select>
      </Field>
      {fields.map(([name, property]) => {
        const id = `${kind}-${name}`;
        const shared = {
          id,
          value: side.values[name] ?? "",
          required: Boolean(shape?.required?.includes(name)) && !property.writeOnly,
          placeholder: property.writeOnly && side.secrets.includes(name) ? "•••••••• set, leave empty to keep it" : "",
        };
        const set = (value: string) => onChange({ ...side, values: { ...side.values, [name]: value } });
        return (
          <Field key={name}>
            <FieldLabel htmlFor={id}>{(name.charAt(0).toUpperCase() + name.slice(1)).replaceAll("_", " ")}</FieldLabel>
            {name === "service_account_key" ? (
              <Textarea
                {...shared}
                rows={3}
                className="font-mono text-xs"
                onChange={(event) => set(event.target.value)}
              />
            ) : (
              <Input
                {...shared}
                type={property.writeOnly ? "password" : "text"}
                autoComplete="off"
                onChange={(event) => set(event.target.value)}
              />
            )}
            {(property.description || property.writeOnly) && (
              <FieldDescription>
                {property.description || "Written once and never shown. It appears in no file, log or fingerprint."}
              </FieldDescription>
            )}
          </Field>
        );
      })}
      {side.type === "local" && (
        <FieldDescription>Relative to the data folder of this project on the server.</FieldDescription>
      )}
      <Button
        type="button"
        size="sm"
        variant="ghost"
        className="self-start text-muted-foreground"
        onClick={() => onChange(UNBOUND)}
      >
        Remove this binding
      </Button>
    </FieldGroup>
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
          The built-in connection <span className="font-mono text-foreground">project</span>, the same on every branch.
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
          <ul className="divide-y text-sm">
            {data.files.map((file) => (
              <li key={file.name} className="flex items-center gap-3 py-1.5">
                <span className="flex-1 truncate font-mono text-[13px]">{file.name}</span>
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
            Nothing uploaded. Dropping a file on the canvas puts it here and adds a source node.
          </p>
        )}
      </CardContent>
    </Card>
  );
}
