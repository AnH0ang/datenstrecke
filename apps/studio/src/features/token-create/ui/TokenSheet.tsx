import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useQuery } from "@tanstack/react-query";
import { CopyIcon } from "lucide-react";
import type { ReactNode } from "react";
import { toast } from "sonner";

import { roleListOptions, type Token } from "@/shared/api";
import { Form, required, useAppForm } from "@/shared/form";
import { Ago, StatusBadge } from "@/shared/kit";
import { moment } from "@/shared/lib/format";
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
            <SheetDescription>
              <Trans>For the command line and for CI. It is sent as a bearer token.</Trans>
            </SheetDescription>
          </SheetHeader>
          {secret ? (
            <div className="flex-1 space-y-4 p-5">
              <Alert>
                <AlertTitle>
                  <Trans>Copy it now</Trans>
                </AlertTitle>
                <AlertDescription>
                  <Trans>It is stored as a hash and cannot be shown again.</Trans>
                </AlertDescription>
              </Alert>
              <div className="flex gap-2">
                <Input
                  readOnly
                  value={secret}
                  className="font-mono text-xs"
                  onFocus={(event) => event.target.select()}
                  aria-label={t`Token`}
                />
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => {
                    void navigator.clipboard.writeText(secret);
                    toast.success(t`Copied`);
                  }}
                >
                  <CopyIcon /> <Trans>Copy</Trans>
                </Button>
              </div>
            </div>
          ) : (
            <FieldGroup className="min-h-0 flex-1 overflow-auto p-5">
              {extra}
              <form.AppField name="name" validators={{ onSubmit: required }}>
                {(field) => (
                  <field.TextField id="token-name" label={t`Name`} maxLength={64} placeholder={t`CI on GitHub`} />
                )}
              </form.AppField>
              <form.Field name="days">
                {(field) => (
                  <Field>
                    <FieldLabel>
                      <Trans>Expires after</Trans>
                    </FieldLabel>
                    <Select value={field.state.value} onValueChange={field.handleChange}>
                      <SelectTrigger aria-label={t`Expires after`}>
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        {[7, 30, 90, 180, 365].map((value) => (
                          <SelectItem key={value} value={String(value)}>
                            <Trans>{value} days</Trans>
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
                    <FieldLabel>
                      <Trans>Scopes</Trans>
                    </FieldLabel>
                    <FieldDescription>
                      <Trans>Give only what the token needs.</Trans>
                    </FieldDescription>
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
                            <span className="block font-mono text-[0.8125rem] leading-4">{scope}</span>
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
                <Trans>Done</Trans>
              </Button>
            ) : (
              <>
                <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
                  <Trans>Cancel</Trans>
                </Button>
                <form.Subscribe selector={({ values }) => !values.name || !values.scopes.length}>
                  {(incomplete) => (
                    <Button type="submit" disabled={incomplete || pending || !ready}>
                      <Trans>Create token</Trans>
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
        <TableHead>
          <Trans>Token</Trans>
        </TableHead>
        <TableHead>{showOwner ? t`Account` : t`Project`}</TableHead>
        <TableHead>
          <Trans>Scopes</Trans>
        </TableHead>
        <TableHead>
          <Trans>Last used</Trans>
        </TableHead>
        <TableHead>
          <Trans>Expires</Trans>
        </TableHead>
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
          <TableCell className="font-mono text-[0.8125rem]">{showOwner ? token.owner : token.project}</TableCell>
          <TableCell className="max-w-56 truncate font-mono text-xs" title={token.scopes.join(", ")}>
            {token.scopes.join(", ")}
          </TableCell>
          <TableCell className="text-muted-foreground">
            {token.last_used_at ? <Ago at={token.last_used_at} /> : t`Never`}
          </TableCell>
          <TableCell>
            {token.expired ? (
              <StatusBadge tone="destructive">
                <Trans>Expired</Trans>
              </StatusBadge>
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
              <Trans>Revoke</Trans>
            </Button>
          </TableCell>
        </TableRow>
      ))}
    </TableBody>
  </Table>
);
