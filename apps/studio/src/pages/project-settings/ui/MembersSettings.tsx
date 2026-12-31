import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BotIcon, KeyRoundIcon, PlusIcon } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { useEnvironment } from "@/entities/environment";
import { TokenSheet, TokenTable } from "@/features/token-create";
import {
  type Binding,
  errorText,
  memberCreateMutation,
  memberDeleteMutation,
  memberInviteMutation,
  memberListOptions,
  principalScopeListOptions,
  roleListOptions,
  serviceAccountCreateMutation,
  serviceAccountDeleteMutation,
  serviceAccountListOptions,
  serviceTokenCreateMutation,
  serviceTokenRevokeMutation,
} from "@/shared/api";
import { Form, useAppForm } from "@/shared/form";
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
import { Input } from "@datenstrecke/ui/components/input";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@datenstrecke/ui/components/sheet";
import { MemberTable } from "@/widgets/member-table";

export function MembersSettings() {
  const { path, allowed } = useEnvironment();
  const client = useQueryClient();
  const members = useQuery(memberListOptions({ path }));
  const services = useQuery(serviceAccountListOptions({ path }));
  const roles = useQuery(roleListOptions());
  const [inspected, setInspected] = useState<Binding | null>(null);
  const [adding, setAdding] = useState(false);
  const [tokenFor, setTokenFor] = useState<{ id: string; name: string } | null>(null);
  const [secret, setSecret] = useState<string | null>(null);
  const [gone, setGone] = useState<{ id: string; name: string } | null>(null);
  const failed = (error: unknown) => toast.error(errorText(error));
  const refresh = () => {
    void client.invalidateQueries({ queryKey: memberListOptions({ path }).queryKey });
    void client.invalidateQueries({ queryKey: serviceAccountListOptions({ path }).queryKey });
  };
  const settings = { onSuccess: refresh, onError: failed };
  const add = useMutation({ ...memberCreateMutation(), ...settings });
  const invite = useMutation({ ...memberInviteMutation(), onError: failed });
  const remove = useMutation({ ...memberDeleteMutation(), ...settings });
  const create = useMutation({ ...serviceAccountCreateMutation(), ...settings });
  const drop = useMutation({ ...serviceAccountDeleteMutation(), ...settings });
  const revoke = useMutation({ ...serviceTokenRevokeMutation(), ...settings });
  const token = useMutation({
    ...serviceTokenCreateMutation(),
    onSuccess: ({ secret: created }) => {
      setSecret(created);
      refresh();
    },
  });
  const account = useAppForm({
    defaultValues: { name: "" },
    onSubmit: ({ value, formApi }) => create.mutate({ path, body: value }, { onSuccess: () => formApi.reset() }),
  });
  const writable = allowed("token:write");
  return (
    <Page>
      <PageHeader
        title={t`Members`}
        description={t`A binding gives a role to a person, a group or a service account, in all environments, in prod or on branches.`}
        actions={
          <ActionButton blocked={allowed("member:write")} onClick={() => setAdding(true)}>
            <PlusIcon /> <Trans>Add member</Trans>
          </ActionButton>
        }
      />
      <Loaded query={members}>
        {(data) => (
          <MemberTable
            data={data}
            blocked={allowed("member:write")}
            pending={add.isPending}
            adding={adding}
            onAdding={setAdding}
            onAdd={(binding, done) => add.mutate({ path, body: binding }, { onSuccess: done })}
            onInvite={(binding, done) => invite.mutate({ path: { ...path, binding: binding.id } }, { onSuccess: done })}
            onRemove={(binding) => remove.mutate({ path: { ...path, binding: binding.id } })}
            onInspect={setInspected}
          />
        )}
      </Loaded>
      <Card className="gap-4 overflow-hidden pt-5 pb-0">
        <CardHeader className="px-5">
          <CardTitle>
            <Trans>Service accounts</Trans>
          </CardTitle>
          <CardDescription>
            <Trans>For CI and other systems. Give one a role above, then a token here.</Trans>
          </CardDescription>
          {/* Below the text where both do not fit beside each other. */}
          <CardAction className="@max-md/card-header:col-start-1 @max-md/card-header:row-start-3 @max-md/card-header:mt-2 @max-md/card-header:justify-self-start">
            <Form form={account} className="flex gap-2">
              <account.Field name="name">
                {(field) => (
                  <>
                    <Input
                      value={field.state.value}
                      onChange={(event) => field.handleChange(event.target.value)}
                      onBlur={field.handleBlur}
                      placeholder="ci"
                      className="h-8 w-32"
                      aria-label={t`Name of the service account`}
                      disabled={Boolean(writable)}
                    />
                    <ActionButton
                      type="submit"
                      size="sm"
                      variant="outline"
                      blocked={writable}
                      disabled={!field.state.value.trim() || create.isPending}
                    >
                      <PlusIcon /> <Trans>Add</Trans>
                    </ActionButton>
                  </>
                )}
              </account.Field>
            </Form>
          </CardAction>
        </CardHeader>
        <Loaded query={services} rows={2}>
          {({ accounts, tokens }) => (
            <>
              <CardContent className={tokens.length ? "px-5" : "px-5 pb-3"}>
                <ul className="divide-y divide-border/20 text-sm">
                  {accounts.map((item) => (
                    <li key={item.id} className="flex items-center gap-3 py-2">
                      <BotIcon className="size-4 text-muted-foreground" />
                      <span className="flex-1">
                        {item.name}{" "}
                        {item.built_in && (
                          <span className="text-xs text-muted-foreground">
                            <Trans>built in, runs the triggers</Trans>
                          </span>
                        )}
                      </span>
                      {!item.built_in && (
                        <>
                          <ActionButton
                            size="sm"
                            variant="ghost"
                            blocked={writable}
                            onClick={() => {
                              setSecret(null);
                              token.reset();
                              setTokenFor(item);
                            }}
                          >
                            <KeyRoundIcon /> <Trans>New token</Trans>
                          </ActionButton>
                          <Button size="sm" variant="ghost" disabled={Boolean(writable)} onClick={() => setGone(item)}>
                            <Trans>Delete</Trans>
                          </Button>
                        </>
                      )}
                    </li>
                  ))}
                </ul>
              </CardContent>
              {tokens.length > 0 && (
                <div className="border-t">
                  <TokenTable
                    showOwner
                    tokens={tokens}
                    blocked={writable}
                    onRevoke={(item) => revoke.mutate({ path: { ...path, token: item.id } })}
                  />
                </div>
              )}
            </>
          )}
        </Loaded>
      </Card>
      <TokenSheet
        open={tokenFor !== null}
        onOpenChange={(open) => !open && setTokenFor(null)}
        title={t`Token for ${tokenFor?.name ?? ""}`}
        offered={(roles.data?.scopes ?? []).filter((scope) => !scope.instance_only).map((scope) => scope.scope)}
        secret={secret}
        error={token.isError ? errorText(token.error) : undefined}
        pending={token.isPending}
        onSubmit={(values) => tokenFor && token.mutate({ path: { ...path, account: tokenFor.id }, body: values })}
      />
      <EffectiveScopes binding={inspected} onClose={() => setInspected(null)} />
      <Confirm
        open={gone !== null}
        onOpenChange={() => setGone(null)}
        title={t`Delete the service account ${gone?.name ?? ""}?`}
        description={t`Its tokens stop working at once, and its roles are removed.`}
        action={t`Delete`}
        destructive
        onConfirm={() => gone && drop.mutate({ path: { ...path, account: gone.id } })}
      />
    </Page>
  );
}

/** Everything a member may do, from all of their roles together. */
function EffectiveScopes({ binding, onClose }: { binding: Binding | null; onClose: () => void }) {
  const { project } = useEnvironment();
  const scopes = useQuery({
    ...principalScopeListOptions({ path: { project, principal: binding?.principal_id ?? "" } }),
    enabled: binding !== null,
  });
  return (
    <Sheet open={binding !== null} onOpenChange={(open) => !open && onClose()}>
      <SheetContent className="sm:max-w-120">
        <SheetHeader>
          <SheetTitle>
            <Trans>What {binding?.name} may do</Trans>
          </SheetTitle>
          <SheetDescription>
            <Trans>All roles together, also those from groups and from the instance.</Trans>
          </SheetDescription>
        </SheetHeader>
        <div className="min-h-0 flex-1 space-y-6 overflow-auto p-5">
          <Loaded query={scopes} rows={3}>
            {(data) =>
              (["prod", "dev"] as const).map((kind) => (
                <section key={kind} className="space-y-2">
                  <h3 className="text-sm font-bold">{kind === "prod" ? t`In prod` : t`On branches`}</h3>
                  <div className="flex flex-wrap gap-1">
                    {data[kind].map((scope) => (
                      <Badge key={scope} variant="outline" className="font-mono font-normal">
                        {scope}
                      </Badge>
                    ))}
                    {!data[kind].length && (
                      <p className="text-sm text-muted-foreground">
                        <Trans>Nothing</Trans>
                      </p>
                    )}
                  </div>
                </section>
              ))
            }
          </Loaded>
        </div>
      </SheetContent>
    </Sheet>
  );
}
