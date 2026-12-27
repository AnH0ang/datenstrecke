import { Alert, AlertDescription, AlertTitle } from "@datenstrecke/ui/components/alert";
import { Button } from "@datenstrecke/ui/components/button";
import { Checkbox } from "@datenstrecke/ui/components/checkbox";
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@datenstrecke/ui/components/field";
import { Input } from "@datenstrecke/ui/components/input";
import { Label } from "@datenstrecke/ui/components/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@datenstrecke/ui/components/select";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetFooter,
  SheetHeader,
  SheetTitle,
} from "@datenstrecke/ui/components/sheet";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@datenstrecke/ui/components/table";
import { useQuery } from "@tanstack/react-query";
import { CopyIcon } from "lucide-react";
import type { ReactNode } from "react";
import { toast } from "sonner";

import { roleListOptions, type Token } from "@/shared/api";
import { Form, required, useAppForm } from "@/shared/form";
import { Ago, StatusBadge } from "@/shared/kit";
import { moment } from "@/shared/lib/format";

type Values = { name: string; scopes: string[]; days: number };
type Props = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  /** Scopes that can be given. */
  offered: string[];
  extra?: ReactNode;
  secret: string | null;
  error?: string | undefined;
  pending: boolean;
  ready?: boolean;
  onSubmit: (values: Values) => void;
};

/** A token carries a subset of its owner's scopes, is bound to one project and must expire. */
export function TokenSheet({
  open,
  onOpenChange,
  title,
  offered,
  extra,
  secret,
  error,
  pending,
  ready = true,
  onSubmit,
}: Props) {
  const { data } = useQuery(roleListOptions());
  const form = useAppForm({
    defaultValues: { name: "", days: "90", scopes: [] as string[] },
    onSubmit: ({ value: { name, days, scopes } }) =>
      onSubmit({ name, scopes: scopes.filter((scope) => offered.includes(scope)), days: Number(days) }),
  });
  const texts = Object.fromEntries((data?.scopes ?? []).map((item) => [item.scope, item.description]));
  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent className="sm:max-w-120">
        <Form form={form} className="flex h-full min-h-0 flex-col">
          <SheetHeader>
            <SheetTitle>{title}</SheetTitle>
            <SheetDescription>For the command line and for CI. It is sent as a bearer token.</SheetDescription>
          </SheetHeader>
          {secret ? (
            <div className="flex-1 space-y-4 p-5">
              <Alert>
                <AlertTitle>Copy it now</AlertTitle>
                <AlertDescription>It is stored as a hash and cannot be shown again.</AlertDescription>
              </Alert>
              <div className="flex gap-2">
                <Input
                  readOnly
                  value={secret}
                  className="font-mono text-xs"
                  onFocus={(event) => event.target.select()}
                  aria-label="Token"
                />
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => {
                    void navigator.clipboard.writeText(secret);
                    toast.success("Copied");
                  }}
                >
                  <CopyIcon /> Copy
                </Button>
              </div>
            </div>
          ) : (
            <FieldGroup className="min-h-0 flex-1 overflow-auto p-5">
              {extra}
              <form.AppField name="name" validators={{ onSubmit: required }}>
                {(field) => <field.TextField id="token-name" label="Name" maxLength={64} placeholder="CI on GitHub" />}
              </form.AppField>
              <form.Field name="days">
                {(field) => (
                  <Field>
                    <FieldLabel>Expires after</FieldLabel>
                    <Select value={field.state.value} onValueChange={field.handleChange}>
                      <SelectTrigger aria-label="Expires after">
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        {[7, 30, 90, 180, 365].map((value) => (
                          <SelectItem key={value} value={String(value)}>
                            {value} days
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                  </Field>
                )}
              </form.Field>
              <form.Field name="scopes">
                {(field) => (
                  <Field>
                    <FieldLabel>Scopes</FieldLabel>
                    <FieldDescription>Give only what the token needs.</FieldDescription>
                    <div className="space-y-2.5">
                      {offered.map((scope) => (
                        <Label key={scope} className="items-start font-normal">
                          <Checkbox
                            checked={field.state.value.includes(scope)}
                            onCheckedChange={(on) =>
                              field.handleChange((chosen) =>
                                on ? [...chosen, scope] : chosen.filter((item) => item !== scope),
                              )
                            }
                          />
                          <span>
                            <span className="block font-mono text-[13px] leading-4">{scope}</span>
                            <span className="text-xs text-muted-foreground">{texts[scope]}</span>
                          </span>
                        </Label>
                      ))}
                    </div>
                  </Field>
                )}
              </form.Field>
            </FieldGroup>
          )}
          {error && <p className="px-5 pb-4 text-sm text-destructive-ink">{error}</p>}
          <SheetFooter className="flex-row justify-end">
            {secret ? (
              <Button type="button" onClick={() => onOpenChange(false)}>
                Done
              </Button>
            ) : (
              <>
                <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
                  Cancel
                </Button>
                <form.Subscribe selector={({ values }) => !values.name || !values.scopes.length}>
                  {(incomplete) => (
                    <Button type="submit" disabled={incomplete || pending || !ready}>
                      Create token
                    </Button>
                  )}
                </form.Subscribe>
              </>
            )}
          </SheetFooter>
        </Form>
      </SheetContent>
    </Sheet>
  );
}

export const TokenTable = ({
  tokens,
  showOwner,
  onRevoke,
  blocked,
}: {
  tokens: Token[];
  showOwner?: boolean;
  onRevoke: (token: Token) => void;
  blocked?: string | undefined;
}) => (
  <Table>
    <TableHeader>
      <TableRow>
        <TableHead>Token</TableHead>
        <TableHead>{showOwner ? "Account" : "Project"}</TableHead>
        <TableHead>Scopes</TableHead>
        <TableHead>Last used</TableHead>
        <TableHead>Expires</TableHead>
        <TableHead className="w-24" />
      </TableRow>
    </TableHeader>
    <TableBody>
      {tokens.map((token) => (
        <TableRow key={token.id} className="h-14">
          <TableCell>
            <div className="font-bold">{token.name}</div>
            <div className="font-mono text-xs text-muted-foreground">{token.prefix}…</div>
          </TableCell>
          <TableCell className="font-mono text-[13px]">{showOwner ? token.owner : token.project}</TableCell>
          <TableCell className="max-w-56 truncate font-mono text-xs" title={token.scopes.join(", ")}>
            {token.scopes.join(", ")}
          </TableCell>
          <TableCell className="text-muted-foreground">
            {token.last_used_at ? <Ago at={token.last_used_at} /> : "Never"}
          </TableCell>
          <TableCell>
            {token.expired ? (
              <StatusBadge tone="destructive">Expired</StatusBadge>
            ) : (
              <span className="text-muted-foreground">{moment(token.expires_at)}</span>
            )}
          </TableCell>
          <TableCell className="text-right">
            <Button
              variant="ghost"
              size="sm"
              disabled={Boolean(blocked)}
              title={blocked}
              onClick={() => onRevoke(token)}
            >
              Revoke
            </Button>
          </TableCell>
        </TableRow>
      ))}
    </TableBody>
  </Table>
);
