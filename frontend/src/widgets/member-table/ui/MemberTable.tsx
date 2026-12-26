import { BotIcon, UsersIcon, UserIcon } from "lucide-react";
import { useState } from "react";

import { useSession } from "@/entities/session";
import type { Binding, MemberListOutput, PrincipalKind } from "@/shared/api";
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
  onRemove,
  onInspect,
}: Props) {
  const [removing, setRemoving] = useState<Binding | null>(null);
  const [value, setValue] = useState<NewBinding>({ kind: "person", principal: "", role: "", environments: "all" });
  // Without a provider, people make their own accounts before they can be given a role.
  const signUp = !useSession().data?.provider;
  const role = data.roles.find((item) => item.id === value.role);
  return (
    <>
      <Card className="overflow-hidden py-0">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Member</TableHead>
              <TableHead>Role</TableHead>
              {!instance && <TableHead>Environments</TableHead>}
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
                      <span className="flex size-8 items-center justify-center rounded-full bg-muted">
                        <Icon className="size-4 text-muted-foreground" />
                      </span>
                      <span>
                        <span className="block font-bold">{binding.name}</span>
                        <span className="block text-xs text-muted-foreground">
                          {binding.kind === "person"
                            ? binding.email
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
                        {binding.environments}
                      </StatusBadge>
                    </TableCell>
                  )}
                  <TableCell className="space-x-1 text-right">
                    {onInspect && binding.kind !== "group" && (
                      <Button size="sm" variant="ghost" onClick={() => onInspect(binding)}>
                        Scopes
                      </Button>
                    )}
                    <Button
                      size="sm"
                      variant="ghost"
                      disabled={Boolean(blocked)}
                      title={blocked}
                      onClick={() => setRemoving(binding)}
                    >
                      Remove
                    </Button>
                  </TableCell>
                </TableRow>
              );
            })}
          </TableBody>
        </Table>
      </Card>
      <Sheet open={adding} onOpenChange={setAdding}>
        <SheetContent className="sm:max-w-[480px]">
          <form
            className="flex h-full flex-col"
            onSubmit={(event) => {
              event.preventDefault();
              onAdd(value, () => {
                setAdding(false);
                setValue({ ...value, principal: "" });
              });
            }}
          >
            <SheetHeader>
              <SheetTitle>{instance ? "Give access to the instance" : "Add a member"}</SheetTitle>
              <SheetDescription>You can give only scopes that you hold yourself.</SheetDescription>
            </SheetHeader>
            <FieldGroup className="flex-1 overflow-auto px-4">
              <Field>
                <FieldLabel>Who</FieldLabel>
                <ToggleGroup
                  type="single"
                  variant="outline"
                  size="sm"
                  value={value.kind}
                  onValueChange={(kind) => kind && setValue({ ...value, kind: kind as PrincipalKind, principal: "" })}
                >
                  <ToggleGroupItem value="person">Person</ToggleGroupItem>
                  <ToggleGroupItem value="group">Group</ToggleGroupItem>
                  {!instance && <ToggleGroupItem value="service">Service account</ToggleGroupItem>}
                </ToggleGroup>
                <Combobox
                  free={value.kind === "group" || (value.kind === "person" && !signUp)}
                  mono={false}
                  value={value.principal}
                  onChange={(principal) => setValue({ ...value, principal })}
                  options={data.principals
                    .filter((item) => item.kind === value.kind)
                    .map((item) => ({ value: item.id, label: item.name, hint: item.email }))}
                  placeholder="Choose…"
                />
                <FieldDescription>
                  {value.kind === "person" && signUp ? "Pick a person. Somebody new signs up first" : HINTS[value.kind]}
                </FieldDescription>
              </Field>
              <Field>
                <FieldLabel>Role</FieldLabel>
                <Combobox
                  value={value.role}
                  onChange={(next) => setValue({ ...value, role: next })}
                  options={data.roles.map((item) => ({ value: item.id, label: item.name, hint: item.description }))}
                  placeholder="Choose a role"
                />
                {role && <FieldDescription className="font-mono text-xs">{role.scopes.join(", ")}</FieldDescription>}
              </Field>
              {!instance && (
                <Field>
                  <FieldLabel>Environments</FieldLabel>
                  <ToggleGroup
                    type="single"
                    variant="outline"
                    size="sm"
                    value={value.environments}
                    onValueChange={(next) =>
                      next && setValue({ ...value, environments: next as NewBinding["environments"] })
                    }
                  >
                    <ToggleGroupItem value="all">All</ToggleGroupItem>
                    <ToggleGroupItem value="prod">prod</ToggleGroupItem>
                    <ToggleGroupItem value="dev">Branches</ToggleGroupItem>
                  </ToggleGroup>
                  <FieldDescription>
                    developer on branches and viewer on prod gives a four-eyes rule: such a person builds anything on a
                    branch, and somebody else publishes it.
                  </FieldDescription>
                </Field>
              )}
            </FieldGroup>
            <SheetFooter className="flex-row justify-end">
              <Button type="button" variant="outline" onClick={() => setAdding(false)}>
                Cancel
              </Button>
              <Button type="submit" disabled={!value.principal || !value.role || pending}>
                Add
              </Button>
            </SheetFooter>
          </form>
        </SheetContent>
      </Sheet>
      <Confirm
        open={removing !== null}
        onOpenChange={() => setRemoving(null)}
        title={`Remove ${removing?.role ?? ""} from ${removing?.name ?? ""}?`}
        description="It takes effect at once. Other roles of the same member stay."
        action="Remove"
        destructive
        onConfirm={() => removing && onRemove(removing)}
      />
    </>
  );
}
