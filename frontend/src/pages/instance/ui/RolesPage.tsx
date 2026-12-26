import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { PlusIcon } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { useInstanceAllowed } from "@/entities/session";
import {
  errorText,
  type Role,
  roleCreateMutation,
  roleDeleteMutation,
  roleListOptions,
  roleUpdateMutation,
  type Scope,
} from "@/shared/api";
import { ActionButton, Chip, Confirm, Loaded, Page, PageHeader } from "@/shared/kit";
import { plural } from "@/shared/lib/format";
import { Badge } from "@/shared/ui/badge";
import { Button } from "@/shared/ui/button";
import { Card, CardAction, CardContent, CardDescription, CardHeader, CardTitle } from "@/shared/ui/card";
import { Checkbox } from "@/shared/ui/checkbox";
import { Field, FieldGroup, FieldLabel } from "@/shared/ui/field";
import { Input } from "@/shared/ui/input";
import { Label } from "@/shared/ui/label";
import { Sheet, SheetContent, SheetDescription, SheetFooter, SheetHeader, SheetTitle } from "@/shared/ui/sheet";

type Draft = { id?: string; name: string; description: string; scopes: string[] };

export function RolesPage() {
  const allowed = useInstanceAllowed();
  const client = useQueryClient();
  const roles = useQuery(roleListOptions());
  const [draft, setDraft] = useState<Draft | null>(null);
  const [deleting, setDeleting] = useState<Role | null>(null);
  const done = () => {
    setDraft(null);
    void client.invalidateQueries({ queryKey: roleListOptions().queryKey });
  };
  const failed = (error: unknown) => toast.error(errorText(error));
  const create = useMutation({ ...roleCreateMutation(), onSuccess: done, onError: failed });
  const update = useMutation({ ...roleUpdateMutation(), onSuccess: done, onError: failed });
  const remove = useMutation({ ...roleDeleteMutation(), onSuccess: done, onError: failed });
  const blocked = allowed("role:write");
  return (
    <Page>
      <PageHeader
        title="Roles"
        description="A role is a named set of scopes. Preset roles cannot be edited."
        actions={
          <ActionButton blocked={blocked} onClick={() => setDraft({ name: "", description: "", scopes: [] })}>
            <PlusIcon /> New role
          </ActionButton>
        }
      />
      <Loaded query={roles}>
        {({ roles: all, scopes }) => (
          <>
            <div className="grid gap-4 md:grid-cols-2">
              {all.map((role) => (
                <Card key={role.id} className="gap-3 py-5">
                  <CardHeader className="px-5">
                    <CardTitle className="flex items-center gap-2 font-mono text-[15px]">
                      {role.name}
                      {role.preset && (
                        <Badge variant="secondary" className="font-sans">
                          preset
                        </Badge>
                      )}
                      {role.instance && (
                        <Badge variant="outline" className="font-sans">
                          instance
                        </Badge>
                      )}
                    </CardTitle>
                    <CardDescription>{role.description}</CardDescription>
                    {!role.preset && !blocked && (
                      <CardAction className="space-x-1">
                        <Button size="sm" variant="ghost" onClick={() => setDraft(role)}>
                          Edit
                        </Button>
                        <Button size="sm" variant="ghost" onClick={() => setDeleting(role)}>
                          Delete
                        </Button>
                      </CardAction>
                    )}
                  </CardHeader>
                  <CardContent className="px-5">
                    <p className="mb-2 text-xs text-muted-foreground">
                      {role.scopes.includes("*") ? "Every scope" : plural(role.scopes.length, "scope")}
                    </p>
                    <div className="flex flex-wrap gap-1">
                      {role.scopes.map((scope) => (
                        <Chip key={scope}>{scope}</Chip>
                      ))}
                    </div>
                  </CardContent>
                </Card>
              ))}
            </div>
            <RoleSheet
              draft={draft}
              scopes={scopes}
              pending={create.isPending || update.isPending}
              onChange={setDraft}
              onSubmit={({ id, name, description, scopes: chosen }) => {
                const body = { name, description, scopes: chosen };
                if (id) update.mutate({ path: { role: id }, body });
                else create.mutate({ body });
              }}
            />
          </>
        )}
      </Loaded>
      <Confirm
        open={deleting !== null}
        onOpenChange={() => setDeleting(null)}
        title={
          <>
            Delete the role <span className="font-mono">{deleting?.name}</span>?
          </>
        }
        description="A role that somebody still holds cannot be deleted."
        action="Delete"
        destructive
        onConfirm={() => deleting && remove.mutate({ path: { role: deleting.id } })}
      />
    </Page>
  );
}

function RoleSheet({
  draft,
  scopes,
  pending,
  onChange,
  onSubmit,
}: {
  draft: Draft | null;
  scopes: Scope[];
  pending: boolean;
  onChange: (draft: Draft | null) => void;
  onSubmit: (draft: Draft) => void;
}) {
  const chosen = draft?.scopes ?? [];
  return (
    <Sheet open={draft !== null} onOpenChange={(open) => !open && onChange(null)}>
      <SheetContent className="data-[side=right]:sm:max-w-[480px]">
        {draft && (
          <form
            className="flex h-full min-h-0 flex-col"
            onSubmit={(event) => {
              event.preventDefault();
              onSubmit(draft);
            }}
          >
            <SheetHeader>
              <SheetTitle>{draft.id ? "Edit role" : "New role"}</SheetTitle>
              <SheetDescription>You can give only scopes that you hold yourself.</SheetDescription>
            </SheetHeader>
            <FieldGroup className="min-h-0 flex-1 overflow-auto px-8">
              <Field>
                <FieldLabel htmlFor="role-name">Name</FieldLabel>
                <Input
                  id="role-name"
                  required
                  value={draft.name}
                  onChange={(event) => onChange({ ...draft, name: event.target.value })}
                  className="font-mono"
                />
              </Field>
              <Field>
                <FieldLabel htmlFor="role-about">Description</FieldLabel>
                <Input
                  id="role-about"
                  value={draft.description}
                  onChange={(event) => onChange({ ...draft, description: event.target.value })}
                />
              </Field>
              <Field>
                <FieldLabel>Scopes</FieldLabel>
                <div className="space-y-2.5">
                  {scopes.map((item) => (
                    <Label key={item.scope} className="items-start text-sm font-normal tracking-normal normal-case">
                      <Checkbox
                        checked={chosen.includes(item.scope)}
                        onCheckedChange={(on) =>
                          onChange({
                            ...draft,
                            scopes: on ? [...chosen, item.scope] : chosen.filter((scope) => scope !== item.scope),
                          })
                        }
                      />
                      <span>
                        <span className="block font-mono text-[13px] leading-4">{item.scope}</span>
                        <span className="text-xs text-muted-foreground">
                          {item.description}
                          {item.per_environment && " · per environment"}
                          {item.instance_only && " · instance only"}
                        </span>
                      </span>
                    </Label>
                  ))}
                </div>
              </Field>
            </FieldGroup>
            <SheetFooter className="flex-row justify-end">
              <Button type="submit" disabled={!draft.name || !chosen.length || pending}>
                Save role
              </Button>
            </SheetFooter>
          </form>
        )}
      </SheetContent>
    </Sheet>
  );
}
