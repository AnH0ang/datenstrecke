import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Link, useSearch } from "@tanstack/react-router";

import { useSession } from "@/entities/session";
import { errorText, sessionCreateMutation, sessionGetQueryKey } from "@/shared/api";
import { email, every, Form, required, useAppForm } from "@/shared/form";
import { Button } from "@datenstrecke/ui/components/button";
import { FieldDescription, FieldError, FieldGroup, FieldSeparator } from "@datenstrecke/ui/components/field";

import { CodeForm } from "./CodeForm";
import { Entrance } from "./Entrance";
import { ProviderButtons } from "./ProviderButtons";

export function SignInPage() {
  const { to = "/", refused, changed } = useSearch({ from: "/sign-in" });
  const { data: session } = useSession();
  const providers = session?.providers ?? [];
  const company = providers.some(({ id }) => id === "oidc");
  const client = useQueryClient();
  const enter = async () => {
    await client.invalidateQueries({ queryKey: sessionGetQueryKey() });
    window.location.assign(to);
  };
  const signIn = useMutation({
    ...sessionCreateMutation(),
    onSuccess: async ({ second_factor }) => {
      if (!second_factor) await enter();
    },
  });
  const form = useAppForm({
    defaultValues: { email: "", password: "" },
    onSubmit: ({ value }) => signIn.mutate({ body: value }),
  });
  if (signIn.data?.second_factor)
    return (
      <Entrance title={t`Sign in`} description={t`Your account has a second factor.`}>
        <CodeForm
          onSignedIn={() => void enter()}
          onRestart={() => {
            signIn.reset();
            form.reset();
          }}
        />
      </Entrance>
    );
  return (
    <Entrance title={t`Sign in`} description={t`Build, run and ship data flows and models.`}>
      <FieldGroup>
        {refused && (
          <FieldError>
            {refused === "second-factor"
              ? t`Your account has a second factor. Sign in with your password and a code, or ask an administrator to take the second factor away.`
              : t`You were not let in. Check that the provider has verified your e-mail address, or ask an administrator.`}
          </FieldError>
        )}
        {changed && (
          <p className="text-sm font-medium">
            <Trans>Your password is changed. Sign in with the new one.</Trans>
          </p>
        )}
        {providers.length > 0 && <ProviderButtons providers={providers} to={to} />}
        {providers.length > 0 && session?.password_sign_in && (
          <FieldSeparator>
            <Trans>or</Trans>
          </FieldSeparator>
        )}
        {session?.password_sign_in && (
          <Form form={form}>
            <FieldGroup>
              <form.AppField name="email" validators={{ onSubmit: every(required, email) }}>
                {(field) => <field.TextField id="email" label={t`E-mail`} type="email" autoComplete="username" />}
              </form.AppField>
              <form.AppField name="password" validators={{ onSubmit: required }}>
                {(field) => (
                  <field.TextField
                    id="password"
                    label={t`Password`}
                    type="password"
                    autoComplete="current-password"
                    error={signIn.isError ? errorText(signIn.error) : undefined}
                  />
                )}
              </form.AppField>
              <Button type="submit" variant={company ? "outline" : "default"} disabled={signIn.isPending}>
                <Trans>Sign in</Trans>
              </Button>
              <FieldDescription className="text-center">
                <Link to="/forgot-password">
                  <Trans>Forgot your password?</Trans>
                </Link>
              </FieldDescription>
            </FieldGroup>
          </Form>
        )}
        {session && providers.length === 0 && !session.password_sign_in && (
          <p className="text-sm text-muted-foreground">
            <Trans>No way to sign in is configured. Set an identity provider in the environment of the server.</Trans>
          </p>
        )}
        <FieldDescription className="text-center">
          <Trans>
            New here? <Link to="/sign-up">Sign up</Link>
          </Trans>
        </FieldDescription>
      </FieldGroup>
    </Entrance>
  );
}
