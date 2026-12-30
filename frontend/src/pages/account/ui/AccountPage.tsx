import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { KeyRoundIcon, PlusIcon } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { useSession } from "@/entities/session";
import { TokenSheet, TokenTable } from "@/features/token-create";
import {
  errorText,
  projectListOptions,
  scopeListOptions,
  type Token,
  tokenCreateMutation,
  tokenListOptions,
  tokenRevokeMutation,
} from "@/shared/api";
import { Code, Combobox, Confirm, EmptyState, Facts, Loaded, Page, PageHeader } from "@/shared/kit";
import { Button } from "@/shared/ui/button";
import { Card, CardAction, CardContent, CardDescription, CardHeader, CardTitle } from "@/shared/ui/card";
import { Field, FieldLabel } from "@/shared/ui/field";

import { PasswordCard } from "./PasswordCard";
import { SecondFactorCard } from "./SecondFactorCard";

export function AccountPage() {
  const { data: session } = useSession();
  const client = useQueryClient();
  const tokens = useQuery(tokenListOptions());
  const { data: projects } = useQuery(projectListOptions());
  const [open, setOpen] = useState(false);
  const [project, setProject] = useState("");
  const [secret, setSecret] = useState<string | null>(null);
  const [revoking, setRevoking] = useState<Token | null>(null);
  const { data: held } = useQuery({ ...scopeListOptions({ path: { project } }), enabled: project !== "" });
  const refresh = () => client.invalidateQueries({ queryKey: tokenListOptions().queryKey });
  const create = useMutation({
    ...tokenCreateMutation(),
    onSuccess: ({ secret: created }) => {
      setSecret(created);
      void refresh();
    },
  });
  const revoke = useMutation({
    ...tokenRevokeMutation(),
    onSuccess: () => {
      toast.success("The token is revoked");
      void refresh();
    },
    onError: (error) => toast.error(errorText(error)),
  });
  const user = session?.user;
  const add = (
    <Button
      size="sm"
      onClick={() => {
        setSecret(null);
        create.reset();
        setOpen(true);
      }}
    >
      <PlusIcon /> New token
    </Button>
  );
  return (
    <Page>
      <PageHeader title="Account" description="Your profile, how you sign in, and your tokens." />
      <Card className="gap-4 py-5">
        <CardHeader className="px-5">
          <CardTitle>Profile</CardTitle>
        </CardHeader>
        <CardContent className="px-5">
          <Facts
            items={{
              Name: user?.name ?? "",
              "E-mail": user?.email ?? "",
              Groups: user?.groups.join(", ") || "None",
            }}
          />
        </CardContent>
      </Card>
      {session?.password_sign_in && user?.has_password && (
        <>
          <PasswordCard />
          <SecondFactorCard />
        </>
      )}
      <Card className="gap-4 overflow-hidden pt-5 pb-0">
        <CardHeader className="px-5">
          <CardTitle>Personal tokens</CardTitle>
          <CardDescription>
            For the command line and for scripts. Each works in one project and never has more scopes than you.
          </CardDescription>
          <CardAction>{add}</CardAction>
        </CardHeader>
        <Loaded query={tokens} rows={2}>
          {({ tokens: all }) =>
            all.length ? (
              <TokenTable tokens={all} onRevoke={setRevoking} />
            ) : (
              <EmptyState icon={KeyRoundIcon} title="No tokens" className="border-0 pb-8">
                Create one to use <Code>datenstrecke push</Code> and <Code>build --remote</Code>.
              </EmptyState>
            )
          }
        </Loaded>
      </Card>
      <TokenSheet
        open={open}
        onOpenChange={setOpen}
        title="New personal token"
        offered={[...new Set([...(held?.prod ?? []), ...(held?.dev ?? [])])]}
        extra={
          <Field>
            <FieldLabel>Project</FieldLabel>
            <Combobox
              value={project}
              onChange={setProject}
              options={(projects?.projects ?? []).map((item) => ({ value: item.slug }))}
              placeholder="Choose a project"
            />
          </Field>
        }
        ready={project !== ""}
        secret={secret}
        error={create.isError ? errorText(create.error) : undefined}
        pending={create.isPending}
        onSubmit={(values) => create.mutate({ body: { ...values, project } })}
      />
      <Confirm
        open={revoking !== null}
        onOpenChange={() => setRevoking(null)}
        title={`Revoke ${revoking?.name ?? ""}?`}
        description="Everything that uses it stops working at once."
        action="Revoke"
        destructive
        onConfirm={() => revoking && revoke.mutate({ path: { token: revoking.id } })}
      />
    </Page>
  );
}
