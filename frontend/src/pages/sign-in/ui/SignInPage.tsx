import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Link, useSearch } from "@tanstack/react-router";

import { useSession } from "@/entities/session";
import { errorText, sessionCreateMutation, sessionGetQueryKey } from "@/shared/api";
import { email, every, Form, required, useAppForm } from "@/shared/form";
import { Button } from "@/shared/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/shared/ui/card";
import { FieldDescription, FieldError, FieldGroup, FieldSeparator } from "@/shared/ui/field";

import { ProviderIcon } from "./ProviderIcon";

const csrf = () => /csrftoken=([^;]+)/.exec(document.cookie)?.[1] ?? "";

export function SignInPage() {
  const { to = "/", refused } = useSearch({ from: "/sign-in" });
  const { data: session } = useSession();
  const providers = session?.providers ?? [];
  const company = providers.some(({ id }) => id === "oidc");
  const client = useQueryClient();
  const signIn = useMutation({
    ...sessionCreateMutation(),
    onSuccess: async () => {
      await client.invalidateQueries({ queryKey: sessionGetQueryKey() });
      window.location.assign(to);
    },
  });
  const form = useAppForm({
    defaultValues: { email: "", password: "" },
    onSubmit: ({ value }) => signIn.mutate({ body: value }),
  });
  return (
    <main className="flex min-h-svh flex-col items-center justify-center paper gap-6 bg-background p-6">
      <div className="flex items-center gap-2 text-xl font-extrabold tracking-tight">
        <img src={`${import.meta.env.BASE_URL}icon.svg`} alt="" className="size-9" /> datenstrecke
      </div>
      <Card className="w-full max-w-sm">
        <CardHeader>
          <CardTitle className="text-xl">
            <Trans>Sign in</Trans>
          </CardTitle>
          <CardDescription>
            <Trans>Build, run and ship data flows and models.</Trans>
          </CardDescription>
        </CardHeader>
        <CardContent>
          <FieldGroup>
            {refused && (
              <FieldError>
                <Trans>
                  You were not let in. Check that the provider has verified your e-mail address, or ask an
                  administrator.
                </Trans>
              </FieldError>
            )}
            {providers.length > 0 && (
              <div className="flex flex-col gap-3">
                {providers.map(({ id, name, url }) => (
                  // The provider's flow is a page load, not a request of the Studio.
                  <form key={id} method="post" action={`${url}?next=${encodeURIComponent(to)}`}>
                    <input type="hidden" name="csrfmiddlewaretoken" value={csrf()} />
                    <Button type="submit" variant={id === "oidc" ? "default" : "outline"} className="w-full">
                      <ProviderIcon id={id} />
                      <Trans>Continue with {name}</Trans>
                    </Button>
                  </form>
                ))}
              </div>
            )}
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
                  {session.sign_up && (
                    <FieldDescription className="text-center">
                      <Trans>
                        New here? <Link to="/sign-up">Sign up</Link>
                      </Trans>
                    </FieldDescription>
                  )}
                </FieldGroup>
              </Form>
            )}
            {session && providers.length === 0 && !session.password_sign_in && (
              <p className="text-sm text-muted-foreground">
                <Trans>
                  No way to sign in is configured. Set an identity provider in the environment of the server.
                </Trans>
              </p>
            )}
          </FieldGroup>
        </CardContent>
      </Card>
    </main>
  );
}
