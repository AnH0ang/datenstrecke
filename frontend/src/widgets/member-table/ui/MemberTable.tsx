import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { BotIcon, UsersIcon, UserIcon } from "lucide-react";
import { useState } from "react";

import type { Binding, MemberListOutput, PrincipalKind } from "@/shared/api";
import { Form, useAppForm } from "@/shared/form";
import { Combobox, Confirm, StatusBadge } from "@/shared/kit";
import { Badge } from "@/shared/ui/badge";
import { Button } from "@/shared/ui/button";
import { Card } from "@/shared/ui/card";
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/shared/ui/field";
import { Sheet, SheetContent, SheetDescription, SheetFooter, SheetHeader, SheetTitle } from "@/shared/ui/sheet";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/shared/ui/table";
import { ToggleGroup, ToggleGroupItem } from "@/shared/ui/toggle-group";

export type NewBinding = { kind: PrincipalKind; principal: string; role: string; environments: "all" | "prod" | "dev" };
type Props = {
  data: MemberListOutput;
  /** An instance role has no environment. */
  instance?: boolean;
  blocked: string | undefined;
  pending: boolean;
  /** The form to add a binding. The page opens it from its header, where every page has its main action. */
  adding: boolean;
  onAdding: (open: boolean) => void;
  onAdd: (binding: NewBinding, done: () => void) => void;
  onRemove: (binding: Binding) => void;
  onInspect?: (binding: Binding) => void;
};

const ICONS = { person: UserIcon, group: UsersIcon, service: BotIcon };
const HINTS = {
  person: t`Pick a person, or type an e-mail address of somebody who has not signed in yet`,
  group: "Groups come from the identity provider. Type the name of a new one",
  service: t`A service account of this project`,
};

/** Bindings of people, groups and service accounts to roles. */
export function MemberTable({
  data,
  instance,
  blocked,
  pending,
  adding,
  onAdding: setAdding,
  onAdd,
  onRemove,
  onInspect,
}: Props) {
  const [removing, setRemoving] = useState<Binding | null>(null);
  const form = useAppForm({
    defaultValues: { kind: "person", principal: "", role: "", environments: "all" } as NewBinding,
    onSubmit: ({ value, formApi }) =>
      onAdd(value, () => {
        setAdding(false);
        formApi.setFieldValue("principal", "");
      }),
  });
  return (
    <>
      <Card className="overflow-hidden py-0">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>
                <Trans>Member</Trans>
              </TableHead>
              <TableHead>
                <Trans>Role</Trans>
              </TableHead>
              {!instance && (
                <TableHead>
                  <Trans>Environments</Trans>
                </TableHead>
              )}
              <TableHead className="w-40" />
            </TableRow>
          </TableHeader>
          <TableBody>
            {data.bindings.map((binding) => {
              const Icon = ICONS[binding.kind as PrincipalKind];
              return (
                <TableRow key={binding.id} className="h-14">
                  <TableCell>
                    <span className="flex items-center gap-3">
                      <span className="flex size-8 shrink-0 items-center justify-center rounded-md border bg-muted">
                        <Icon className="size-4 text-muted-foreground" />
                      </span>
                      <span>
                        <span className="block font-bold">{binding.name}</span>
                        <span className="block text-xs text-muted-foreground">
                          {binding.kind === "person"
                            ? binding.email
                            : binding.kind === "group"
                              ? t`Group from the identity provider`
                              : t`Service account`}
                        </span>
                      </span>
                    </span>
                  </TableCell>
                  <TableCell>
                    <Badge variant="secondary" className="font-mono font-normal">
                      {binding.role}
                    </Badge>
                  </TableCell>
                  {!instance && (
                    <TableCell>
                      <StatusBadge
                        tone={
                          binding.environments === "prod"
                            ? "success"
                            : binding.environments === "dev"
                              ? "info"
                              : "neutral"
                        }
                      >
                        {binding.environments === "all" ? t`All` : binding.environments}
                      </StatusBadge>
                    </TableCell>
                  )}
                  <TableCell className="space-x-1 text-right">
                    {onInspect && binding.kind !== "group" && (
                      <Button size="sm" variant="ghost" onClick={() => onInspect(binding)}>
                        <Trans>Scopes</Trans>
                      </Button>
                    )}
                    <Button
                      size="sm"
                      variant="ghost"
                      disabled={Boolean(blocked)}
                      title={blocked}
                      onClick={() => setRemoving(binding)}
                    >
                      <Trans>Remove</Trans>
                    </Button>
                  </TableCell>
                </TableRow>
              );
            })}
          </TableBody>
        </Table>
      </Card>
      <Sheet open={adding} onOpenChange={setAdding}>
        <SheetContent className="sm:max-w-120">
          <Form form={form} className="flex h-full min-h-0 flex-col">
            <SheetHeader>
              <SheetTitle>{instance ? t`Give access to the instance` : t`Add a member`}</SheetTitle>
              <SheetDescription>
                <Trans>You can give only scopes that you hold yourself.</Trans>
              </SheetDescription>
            </SheetHeader>
            <FieldGroup className="min-h-0 flex-1 overflow-auto p-5">
              <form.Field name="kind" listeners={{ onChange: () => form.setFieldValue("principal", "") }}>
                {({ state: { value: kind }, handleChange }) => (
                  <Field>
                    <FieldLabel>
                      <Trans>Who</Trans>
                    </FieldLabel>
                    <ToggleGroup
                      type="single"
                      variant="outline"
                      size="sm"
                      value={kind}
                      onValueChange={(next) => next && handleChange(next as PrincipalKind)}
                    >
                      <ToggleGroupItem value="person">
                        <Trans>Person</Trans>
                      </ToggleGroupItem>
                      <ToggleGroupItem value="group">
                        <Trans>Group</Trans>
                      </ToggleGroupItem>
                      {!instance && (
                        <ToggleGroupItem value="service">
                          <Trans>Service account</Trans>
                        </ToggleGroupItem>
                      )}
                    </ToggleGroup>
                    <form.Field name="principal">
                      {(field) => (
                        <Combobox
                          free={kind !== "service"}
                          mono={false}
                          value={field.state.value}
                          onChange={field.handleChange}
                          options={data.principals
                            .filter((item) => item.kind === kind)
                            .map((item) => ({ value: item.id, label: item.name, hint: item.email }))}
                          placeholder={t`Choose…`}
                        />
                      )}
                    </form.Field>
                    <FieldDescription>{HINTS[kind]}</FieldDescription>
                  </Field>
                )}
              </form.Field>
              <form.Field name="role">
                {(field) => {
                  const role = data.roles.find((item) => item.id === field.state.value);
                  return (
                    <Field>
                      <FieldLabel>
                        <Trans>Role</Trans>
                      </FieldLabel>
                      <Combobox
                        value={field.state.value}
                        onChange={field.handleChange}
                        options={data.roles.map((item) => ({
                          value: item.id,
                          label: item.name,
                          hint: item.description,
                        }))}
                        placeholder={t`Choose a role`}
                      />
                      {role && (
                        <FieldDescription className="font-mono text-xs">{role.scopes.join(", ")}</FieldDescription>
                      )}
                    </Field>
                  );
                }}
              </form.Field>
              {!instance && (
                <form.Field name="environments">
                  {(field) => (
                    <Field>
                      <FieldLabel>
                        <Trans>Environments</Trans>
                      </FieldLabel>
                      <ToggleGroup
                        type="single"
                        variant="outline"
                        size="sm"
                        value={field.state.value}
                        onValueChange={(next) => next && field.handleChange(next as NewBinding["environments"])}
                      >
                        <ToggleGroupItem value="all">
                          <Trans>All</Trans>
                        </ToggleGroupItem>
                        <ToggleGroupItem value="prod">prod</ToggleGroupItem>
                        <ToggleGroupItem value="dev">
                          <Trans>Branches</Trans>
                        </ToggleGroupItem>
                      </ToggleGroup>
                      <FieldDescription>
                        <Trans>
                          developer on branches and viewer on prod gives a four-eyes rule: such a person builds anything
                          on a branch, and somebody else publishes it.
                        </Trans>
                      </FieldDescription>
                    </Field>
                  )}
                </form.Field>
              )}
            </FieldGroup>
            <SheetFooter className="flex-row justify-end">
              <Button type="button" variant="outline" onClick={() => setAdding(false)}>
                <Trans>Cancel</Trans>
              </Button>
              <form.Subscribe selector={({ values }) => !values.principal || !values.role}>
                {(incomplete) => (
                  <Button type="submit" disabled={incomplete || pending}>
                    <Trans>Add</Trans>
                  </Button>
                )}
              </form.Subscribe>
            </SheetFooter>
          </Form>
        </SheetContent>
      </Sheet>
      <Confirm
        open={removing !== null}
        onOpenChange={() => setRemoving(null)}
        title={t`Remove ${removing?.role ?? ""} from ${removing?.name ?? ""}?`}
        description={t`It takes effect at once. Other roles of the same member stay.`}
        action={t`Remove`}
        destructive
        onConfirm={() => removing && onRemove(removing)}
      />
    </>
  );
}
