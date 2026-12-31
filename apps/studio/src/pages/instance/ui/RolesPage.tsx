import { plural, t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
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
import { Form, required, useAppForm } from "@/shared/form";
import { ActionButton, Confirm, Loaded, Page, PageHeader } from "@/shared/kit";
import { Badge } from "@datenstrecke/ui/components/badge";
import { Button } from "@datenstrecke/ui/components/button";
import {
  Card,
  CardAction,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@datenstrecke/ui/components/card";
import { Checkbox } from "@datenstrecke/ui/components/checkbox";
import { Field, FieldGroup, FieldLabel } from "@datenstrecke/ui/components/field";
import { Label } from "@datenstrecke/ui/components/label";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetFooter,
  SheetHeader,
  SheetTitle,
} from "@datenstrecke/ui/components/sheet";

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
        title={t`Roles`}
        description={t`A role is a named set of scopes. Preset roles cannot be edited.`}
        actions={
          <ActionButton blocked={blocked} onClick={() => setDraft({ name: "", description: "", scopes: [] })}>
            <PlusIcon /> <Trans>New role</Trans>
          </ActionButton>
        }
      />
      <Loaded query={roles}>
        {({ roles: all, scopes }) => (
          <>
            <div className="grid gap-4 md:grid-cols-2">
              {all.map((role) => (
                <Card key={role.id} className="gap-4 py-5">
                  <CardHeader className="px-5">
                    <CardTitle className="flex items-center gap-2 font-mono text-[0.9375rem]">
                      {role.name}
                      {role.preset && (
                        <Badge variant="secondary" className="font-sans">
                          <Trans>Preset</Trans>
                        </Badge>
                      )}
                      {role.instance && (
                        <Badge variant="outline" className="font-sans">
                          <Trans>Instance</Trans>
                        </Badge>
                      )}
                    </CardTitle>
                    <CardDescription>{role.description}</CardDescription>
                    {!role.preset && !blocked && (
                      <CardAction className="flex gap-2">
                        <Button size="sm" variant="outline" onClick={() => setDraft(role)}>
                          <Trans>Edit</Trans>
                        </Button>
                        <Button size="sm" variant="outline" onClick={() => setDeleting(role)}>
                          <Trans>Delete</Trans>
                        </Button>
                      </CardAction>
                    )}
                  </CardHeader>
                  <CardContent className="px-5">
                    <p className="mb-2 text-xs text-muted-foreground">
                      {role.scopes.includes("*")
                        ? t`Every scope`
                        : plural(role.scopes.length, { one: "# scope", other: "# scopes" })}
                    </p>
                    <div className="flex flex-wrap gap-1">
                      {role.scopes.map((scope) => (
                        <Badge key={scope} variant="outline" className="font-mono font-normal">
                          {scope}
                        </Badge>
                      ))}
                    </div>
                  </CardContent>
                </Card>
              ))}
            </div>
            <Sheet open={draft !== null} onOpenChange={(open) => !open && setDraft(null)}>
              <SheetContent className="sm:max-w-120">
                {draft && (
                  <RoleForm
                    draft={draft}
                    scopes={scopes}
                    pending={create.isPending || update.isPending}
                    onCancel={() => setDraft(null)}
                    onSubmit={(body) => {
                      if (draft.id) update.mutate({ path: { role: draft.id }, body });
                      else create.mutate({ body });
                    }}
                  />
                )}
              </SheetContent>
            </Sheet>
          </>
        )}
      </Loaded>
      <Confirm
        open={deleting !== null}
        onOpenChange={() => setDeleting(null)}
        title={t`Delete the role ${deleting?.name ?? ""}?`}
        description={t`A role that somebody still holds cannot be deleted.`}
        action={t`Delete`}
        destructive
        onConfirm={() => deleting && remove.mutate({ path: { role: deleting.id } })}
      />
    </Page>
  );
}

function RoleForm({
  draft: { id, name, description, scopes: held },
  scopes,
  pending,
  onCancel,
  onSubmit,
}: {
  draft: Draft;
  scopes: Scope[];
  pending: boolean;
  onCancel: () => void;
  onSubmit: (role: Omit<Draft, "id">) => void;
}) {
  const form = useAppForm({
    defaultValues: { name, description, scopes: held },
    onSubmit: ({ value }) => onSubmit(value),
  });
  return (
    <Form form={form} className="flex h-full min-h-0 flex-col">
      <SheetHeader>
        <SheetTitle>{id ? t`Edit role` : t`New role`}</SheetTitle>
        <SheetDescription>
          <Trans>You can give only scopes that you hold yourself.</Trans>
        </SheetDescription>
      </SheetHeader>
      <FieldGroup className="min-h-0 flex-1 overflow-auto p-5">
        <form.AppField name="name" validators={{ onSubmit: required }}>
          {(field) => <field.TextField id="role-name" label={t`Name`} className="font-mono" />}
        </form.AppField>
        <form.AppField name="description">
          {(field) => <field.TextField id="role-about" label={t`Description`} />}
        </form.AppField>
        <form.Field name="scopes">
          {(field) => (
            <Field>
              <FieldLabel>
                <Trans>Scopes</Trans>
              </FieldLabel>
              <div className="space-y-2.5">
                {scopes.map((item) => (
                  <Label key={item.scope} className="items-start font-normal">
                    <Checkbox
                      checked={field.state.value.includes(item.scope)}
                      onCheckedChange={(on) =>
                        field.handleChange((chosen) =>
                          on ? [...chosen, item.scope] : chosen.filter((scope) => scope !== item.scope),
                        )
                      }
                    />
                    <span>
                      <span className="block font-mono text-[0.8125rem] leading-4">{item.scope}</span>
                      <span className="text-xs text-muted-foreground">
                        {item.description}
                        {item.per_environment && ` · ${t`per environment`}`}
                        {item.instance_only && ` · ${t`instance only`}`}
                      </span>
                    </span>
                  </Label>
                ))}
              </div>
            </Field>
          )}
        </form.Field>
      </FieldGroup>
      <SheetFooter className="flex-row justify-end">
        <Button type="button" variant="outline" onClick={onCancel}>
          <Trans>Cancel</Trans>
        </Button>
        <form.Subscribe selector={({ values }) => !values.name || !values.scopes.length}>
          {(incomplete) => (
            <Button type="submit" disabled={incomplete || pending}>
              <Trans>Save role</Trans>
            </Button>
          )}
        </form.Subscribe>
      </SheetFooter>
    </Form>
  );
}
