import { useMutation, useQuery } from "@tanstack/react-query";
import { Link, useLocation } from "@tanstack/react-router";

import { useSession } from "@/entities/session";
import { guideOffer } from "@/features/guide";
import { errorText, invitationAcceptMutation, invitationGet, type InvitationGetOutput } from "@/shared/api";
import { Form, required, useAppForm } from "@/shared/form";
import { Loading } from "@/shared/kit";
import { Button } from "@/shared/ui/button";
import { Field, FieldDescription, FieldError, FieldGroup, FieldLabel, FieldSeparator } from "@/shared/ui/field";
import { Input } from "@/shared/ui/input";

import { Entrance } from "./Entrance";
import { ProviderButtons } from "./ProviderButtons";

/** Where the link of an invitation leads. Its secret is behind the #, which a browser never sends anywhere. */
export function InvitationPage() {
  const secret = useLocation({ select: (location) => location.hash });
  const invitation = useQuery({
    queryKey: ["invitation", secret],
    queryFn: async () => (await invitationGet({ body: { secret }, throwOnError: true })).data,
    enabled: secret !== "",
    retry: false,
  });
  if (invitation.data) return <Acceptance secret={secret} invitation={invitation.data} />;
  return (
    <Entrance title="Invitation">
      {invitation.isLoading ? (
        <Loading rows={3} />
      ) : (
        <FieldGroup>
          <FieldError>
            {secret ? errorText(invitation.error) : "This link is not complete. Copy all of it from the message."}
          </FieldError>
          <FieldDescription className="text-center">
            Have an account? <Link to="/sign-in">Sign in</Link>
          </FieldDescription>
        </FieldGroup>
      )}
    </Entrance>
  );
}

function Acceptance({ secret, invitation }: { secret: string; invitation: InvitationGetOutput }) {
  const { data: session } = useSession();
  const { email, project, role, invited_by } = invitation;
  const home = project ? `/projects/${project}/overview` : "/";
  const accept = useMutation({
    ...invitationAcceptMutation(),
    onSuccess: () => {
      // Whoever only joins a project has no demo of their own, so the guide leads through this one.
      if (project) guideOffer(project);
      window.location.assign(home);
    },
  });
  const form = useAppForm({
    defaultValues: { name: "", password: "" },
    onSubmit: ({ value }) => accept.mutate({ body: { ...value, secret } }),
  });
  return (
    <Entrance
      title={`Join ${project || "datenstrecke"}`}
      description={`${invited_by || "Somebody"} gave you the role ${role}. Choose a password to make your account.`}
    >
      <FieldGroup>
        {session && session.providers.length > 0 && (
          <>
            <ProviderButtons providers={session.providers} to={home} />
            <FieldSeparator>or</FieldSeparator>
          </>
        )}
        <Form form={form}>
          <FieldGroup>
            <Field>
              <FieldLabel htmlFor="email">E-mail</FieldLabel>
              <Input id="email" readOnly value={email} autoComplete="username" className="text-muted-foreground" />
            </Field>
            <form.AppField name="name" validators={{ onSubmit: required }}>
              {(field) => <field.TextField id="name" label="Name" autoComplete="name" maxLength={150} />}
            </form.AppField>
            <form.AppField name="password" validators={{ onSubmit: required }}>
              {(field) => (
                <field.TextField
                  id="password"
                  label="Password"
                  type="password"
                  autoComplete="new-password"
                  description="At least 8 characters"
                  error={accept.isError ? errorText(accept.error) : undefined}
                />
              )}
            </form.AppField>
            <Button type="submit" disabled={accept.isPending}>
              Create account
            </Button>
            {session?.user && (
              <FieldDescription className="text-center">
                You are signed in as {session.user.name}. This ends that session in this browser.
              </FieldDescription>
            )}
          </FieldGroup>
        </Form>
      </FieldGroup>
    </Entrance>
  );
}
