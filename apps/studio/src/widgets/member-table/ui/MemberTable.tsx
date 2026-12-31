import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import {
  BotIcon,
  ListChecksIcon,
  MailPlusIcon,
  MoreHorizontalIcon,
  Trash2Icon,
  UserIcon,
  UsersIcon,
} from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import type { Binding, MemberInviteOutput, MemberListOutput, PrincipalKind } from "@/shared/api";
import { Form, useAppForm } from "@/shared/form";
import { Combobox, Confirm, StatusBadge } from "@/shared/kit";
import { Badge } from "@datenstrecke/ui/components/badge";
import { Button } from "@datenstrecke/ui/components/button";
import { Card } from "@datenstrecke/ui/components/card";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@datenstrecke/ui/components/dropdown-menu";
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@datenstrecke/ui/components/field";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetFooter,
  SheetHeader,
  SheetTitle,
} from "@datenstrecke/ui/components/sheet";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@datenstrecke/ui/components/table";
import { ToggleGroup, ToggleGroupItem } from "@datenstrecke/ui/components/toggle-group";

import { InvitationDialog } from "./InvitationDialog";

export type NewBinding = { kind: PrincipalKind; principal: string; role: string; environments: "all" | "prod" | "dev" };
type Props = {
  data: MemberListOutput;
  /** A role on the instance or in an organization has no environment, and no service account can have one. */
  instance?: boolean;
  /** Of the form to add somebody. */
  title?: string;
  blocked: string | undefined;
  pending: boolean;
  /** The form to add a binding. The page opens it from its header, where every page has its main action. */
  adding: boolean;
  onAdding: (open: boolean) => void;
  onAdd: (binding: NewBinding, done: (added: MemberInviteOutput) => void) => void;
  onInvite: (binding: Binding, done: (invited: MemberInviteOutput) => void) => void;
  onRemove: (binding: Binding) => void;
  onInspect?: (binding: Binding) => void;
};

const ICONS = { person: UserIcon, group: UsersIcon, service: BotIcon };
const HINTS = {
  person: t`Pick a person, or type the e-mail address of somebody who is not in the list`,
  group: "Groups come from the identity provider. Type the name of one that is not in the list",
  service: t`A service account of this project`,
};

/** Bindings of people, groups and service accounts to roles. */
export function MemberTable({
  data,
  instance,
  title,
  blocked,
  pending,
  adding,
  onAdding: setAdding,
  onAdd,
  onInvite,
  onRemove,
  onInspect,
}: Props) {
  const [removing, setRemoving] = useState<Binding | null>(null);
  const [link, setLink] = useState("");
  // How the person hears about it. Where nobody wrote to them, there is nothing to say.
  const tell = (told: MemberInviteOutput) => {
    if (told.link) setLink(told.link);
    if (told.stuck)
      toast.warning(t`They need an invitation`, {
        description: t`No e-mail went out. An administrator of the instance can open the menu of this row, click Invite again and pass the link on.`,
        duration: Infinity,
        closeButton: true,
      });
    else if (told.mail === "sent") toast.success(t`An e-mail is on its way`);
    else if (told.mail === "failed")
      toast.error(t`The e-mail could not be sent`, {
        description: t`The role counts all the same. The log of the API has the reason.`,
      });
  };
  const form = useAppForm({
    defaultValues: { kind: "person", principal: "", role: "", environments: "all" } as NewBinding,
    onSubmit: ({ value, formApi }) =>
      onAdd(value, (added) => {
        setAdding(false);
        formApi.setFieldValue("principal", "");
        tell(added);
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
              <TableHead className="w-12" />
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
                            ? binding.pending
                              ? t`Has not signed in yet`
                              : binding.email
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
                  <TableCell>
                    <DropdownMenu>
                      <DropdownMenuTrigger asChild>
                        <Button variant="ghost" size="icon-sm" aria-label={t`Actions for ${binding.name}`}>
                          <MoreHorizontalIcon />
                        </Button>
                      </DropdownMenuTrigger>
                      <DropdownMenuContent align="end">
                        {onInspect && binding.kind !== "group" && (
                          <DropdownMenuItem onSelect={() => onInspect(binding)}>
                            <ListChecksIcon /> <Trans>Scopes</Trans>
                          </DropdownMenuItem>
                        )}
                        {binding.pending && data.invitations && (
                          <DropdownMenuItem disabled={Boolean(blocked)} onSelect={() => onInvite(binding, tell)}>
                            <MailPlusIcon /> <Trans>Invite again</Trans>
                          </DropdownMenuItem>
                        )}
                        <DropdownMenuItem
                          disabled={Boolean(blocked)}
                          variant="destructive"
                          onSelect={() => setRemoving(binding)}
                        >
                          <Trash2Icon /> <Trans>Remove</Trans>
                        </DropdownMenuItem>
                      </DropdownMenuContent>
                    </DropdownMenu>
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
              <SheetTitle>{title ?? (instance ? t`Give access to the instance` : t`Add a member`)}</SheetTitle>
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
        description={
          removing?.pending
            ? t`It takes effect at once, and the invitation stops working.`
            : t`It takes effect at once. Other roles of the same member stay.`
        }
        action={t`Remove`}
        destructive
        onConfirm={() => removing && onRemove(removing)}
      />
      <InvitationDialog link={link} onClose={() => setLink("")} />
    </>
  );
}
