import { useQuery } from "@tanstack/react-query";
import { CopyIcon } from "lucide-react";
import { type ReactNode, useState } from "react";
import { toast } from "sonner";

import { roleListOptions, type Token } from "@/shared/api";
import { Ago, StatusBadge } from "@/shared/kit";
import { moment } from "@/shared/lib/format";
import { Alert, AlertDescription, AlertTitle } from "@/shared/ui/alert";
import { Button } from "@/shared/ui/button";
import { Checkbox } from "@/shared/ui/checkbox";
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/shared/ui/field";
import { Input } from "@/shared/ui/input";
import { Label } from "@/shared/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/shared/ui/select";
import { Sheet, SheetContent, SheetDescription, SheetFooter, SheetHeader, SheetTitle } from "@/shared/ui/sheet";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/shared/ui/table";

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
  const [name, setName] = useState("");
  const [days, setDays] = useState("90");
  const [scopes, setScopes] = useState<string[]>([]);
  const texts = Object.fromEntries((data?.scopes ?? []).map((item) => [item.scope, item.description]));
  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent className="sm:max-w-[480px]">
        <form
          className="flex h-full min-h-0 flex-col"
          onSubmit={(event) => {
            event.preventDefault();
            onSubmit({ name, scopes: scopes.filter((scope) => offered.includes(scope)), days: Number(days) });
          }}
        >
          <SheetHeader>
            <SheetTitle>{title}</SheetTitle>
            <SheetDescription>For the command line and for CI. It is sent as a bearer token.</SheetDescription>
          </SheetHeader>
          {secret ? (
            <div className="flex-1 space-y-4 px-4">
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
            <FieldGroup className="min-h-0 flex-1 overflow-auto px-4">
              {extra}
              <Field>
                <FieldLabel htmlFor="token-name">Name</FieldLabel>
                <Input
                  id="token-name"
                  required
                  maxLength={64}
                  value={name}
                  onChange={(event) => setName(event.target.value)}
                  placeholder="CI on GitHub"
                />
              </Field>
              <Field>
                <FieldLabel>Expires after</FieldLabel>
                <Select value={days} onValueChange={setDays}>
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
              <Field>
                <FieldLabel>Scopes</FieldLabel>
                <FieldDescription>Give only what the token needs.</FieldDescription>
                <div className="space-y-2.5">
                  {offered.map((scope) => (
                    <Label key={scope} className="items-start font-normal">
                      <Checkbox
                        checked={scopes.includes(scope)}
                        onCheckedChange={(on) =>
                          setScopes(on ? [...scopes, scope] : scopes.filter((item) => item !== scope))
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
            </FieldGroup>
          )}
          {error && <p className="px-4 text-sm text-destructive-ink">{error}</p>}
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
                <Button type="submit" disabled={!name || !scopes.length || pending || !ready}>
                  Create token
                </Button>
              </>
            )}
          </SheetFooter>
        </form>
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
              <StatusBadge tone="destructive">expired</StatusBadge>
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
