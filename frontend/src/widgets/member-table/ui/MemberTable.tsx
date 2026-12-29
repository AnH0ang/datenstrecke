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
import { Badge } from "@/shared/ui/badge";
import { Button } from "@/shared/ui/button";
import { Card } from "@/shared/ui/card";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/shared/ui/dropdown-menu";
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/shared/ui/field";
import { Sheet, SheetContent, SheetDescription, SheetFooter, SheetHeader, SheetTitle } from "@/shared/ui/sheet";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/shared/ui/table";
import { ToggleGroup, ToggleGroupItem } from "@/shared/ui/toggle-group";

import { InvitationDialog } from "./InvitationDialog";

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
  onAdd: (binding: NewBinding, done: (added: MemberInviteOutput) => void) => void;
  onInvite: (binding: Binding, done: (invited: MemberInviteOutput) => void) => void;
  onRemove: (binding: Binding) => void;
  onInspect?: (binding: Binding) => void;
};

const ICONS = { person: UserIcon, group: UsersIcon, service: BotIcon };
const HINTS = {
  person: "Pick a person, or type an e-mail address of somebody who has not signed in yet",
  group: "Groups come from the identity provider. Type the name of a new one",
  service: "A service account of this project",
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
      toast.warning("They need an invitation", {
        description:
          "No e-mail went out. An administrator of the instance can open the menu of this row, click Invite again and pass the link on.",
        duration: Infinity,
        closeButton: true,
      });
    else if (told.mail === "sent") toast.success("An e-mail is on its way");
    else if (told.mail === "failed")
      toast.error("The e-mail could not be sent", {
        description: "The role counts all the same. The log of the API has the reason.",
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
              <TableHead>Member</TableHead>
              <TableHead>Role</TableHead>
              {!instance && <TableHead>Environments</TableHead>}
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
                              ? "Has not signed in yet"
                              : binding.email
                            : binding.kind === "group"
                              ? "Group from the identity provider"
                              : "Service account"}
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
                        {binding.environments === "all" ? "All" : binding.environments}
                      </StatusBadge>
                    </TableCell>
                  )}
                  <TableCell>
                    <DropdownMenu>
                      <DropdownMenuTrigger asChild>
                        <Button variant="ghost" size="icon-sm" aria-label={`Actions for ${binding.name}`}>
                          <MoreHorizontalIcon />
                        </Button>
                      </DropdownMenuTrigger>
                      <DropdownMenuContent align="end">
                        {onInspect && binding.kind !== "group" && (
                          <DropdownMenuItem onSelect={() => onInspect(binding)}>
                            <ListChecksIcon /> Scopes
                          </DropdownMenuItem>
                        )}
                        {binding.pending && data.invitations && (
                          <DropdownMenuItem disabled={Boolean(blocked)} onSelect={() => onInvite(binding, tell)}>
                            <MailPlusIcon /> Invite again
                          </DropdownMenuItem>
                        )}
                        <DropdownMenuItem
                          disabled={Boolean(blocked)}
                          variant="destructive"
                          onSelect={() => setRemoving(binding)}
                        >
                          <Trash2Icon /> Remove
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
              <SheetTitle>{instance ? "Give access to the instance" : "Add a member"}</SheetTitle>
              <SheetDescription>You can give only scopes that you hold yourself.</SheetDescription>
            </SheetHeader>
            <FieldGroup className="min-h-0 flex-1 overflow-auto p-5">
              <form.Field name="kind" listeners={{ onChange: () => form.setFieldValue("principal", "") }}>
                {({ state: { value: kind }, handleChange }) => (
                  <Field>
                    <FieldLabel>Who</FieldLabel>
                    <ToggleGroup
                      type="single"
                      variant="outline"
                      size="sm"
                      value={kind}
                      onValueChange={(next) => next && handleChange(next as PrincipalKind)}
                    >
                      <ToggleGroupItem value="person">Person</ToggleGroupItem>
                      <ToggleGroupItem value="group">Group</ToggleGroupItem>
                      {!instance && <ToggleGroupItem value="service">Service account</ToggleGroupItem>}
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
                          placeholder="Choose…"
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
                      <FieldLabel>Role</FieldLabel>
                      <Combobox
                        value={field.state.value}
                        onChange={field.handleChange}
                        options={data.roles.map((item) => ({
                          value: item.id,
                          label: item.name,
                          hint: item.description,
                        }))}
                        placeholder="Choose a role"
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
                      <FieldLabel>Environments</FieldLabel>
                      <ToggleGroup
                        type="single"
                        variant="outline"
                        size="sm"
                        value={field.state.value}
                        onValueChange={(next) => next && field.handleChange(next as NewBinding["environments"])}
                      >
                        <ToggleGroupItem value="all">All</ToggleGroupItem>
                        <ToggleGroupItem value="prod">prod</ToggleGroupItem>
                        <ToggleGroupItem value="dev">Branches</ToggleGroupItem>
                      </ToggleGroup>
                      <FieldDescription>
                        developer on branches and viewer on prod gives a four-eyes rule: such a person builds anything
                        on a branch, and somebody else publishes it.
                      </FieldDescription>
                    </Field>
                  )}
                </form.Field>
              )}
            </FieldGroup>
            <SheetFooter className="flex-row justify-end">
              <Button type="button" variant="outline" onClick={() => setAdding(false)}>
                Cancel
              </Button>
              <form.Subscribe selector={({ values }) => !values.principal || !values.role}>
                {(incomplete) => (
                  <Button type="submit" disabled={incomplete || pending}>
                    Add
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
        title={`Remove ${removing?.role ?? ""} from ${removing?.name ?? ""}?`}
        description={
          removing?.pending
            ? "It takes effect at once, and the invitation stops working."
            : "It takes effect at once. Other roles of the same member stay."
        }
        action="Remove"
        destructive
        onConfirm={() => removing && onRemove(removing)}
      />
      <InvitationDialog link={link} onClose={() => setLink("")} />
    </>
  );
}
