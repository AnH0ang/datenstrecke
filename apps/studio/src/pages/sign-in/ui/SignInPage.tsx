import { Button } from "@datenstrecke/ui/components/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@datenstrecke/ui/components/card";
import { FieldDescription, FieldError, FieldGroup, FieldSeparator } from "@datenstrecke/ui/components/field";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Link, useSearch } from "@tanstack/react-router";

import { useSession } from "@/entities/session";
import { errorText, sessionCreateMutation, sessionGetQueryKey } from "@/shared/api";
import { email, every, Form, required, useAppForm } from "@/shared/form";

const csrf = () => /csrftoken=([^;]+)/.exec(document.cookie)?.[1] ?? "";

export function SignInPage() {
  const { to = "/", refused } = useSearch({ from: "/sign-in" });
  const { data: session } = useSession();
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
        <img src="/icon.svg" alt="" className="size-9" /> datenstrecke
      </div>
      <Card className="w-full max-w-sm">
        <CardHeader>
          <CardTitle className="text-xl">Sign in</CardTitle>
          <CardDescription>Build, run and ship data flows and models.</CardDescription>
        </CardHeader>
        <CardContent>
          <FieldGroup>
            {refused && (
              <FieldError>
                You were not let in. If you have an account with this address already, ask an administrator.
              </FieldError>
            )}
            {session?.provider && (
              // The provider's flow is a page load, not a request of the Studio.
              <form method="post" action={`/accounts/oidc/oidc/login/?next=${encodeURIComponent(to)}`}>
                <input type="hidden" name="csrfmiddlewaretoken" value={csrf()} />
                <Button type="submit" className="w-full">
                  Continue with {session.provider}
                </Button>
              </form>
            )}
            {session?.provider && session.password_sign_in && <FieldSeparator>or</FieldSeparator>}
            {session?.password_sign_in && (
              <Form form={form}>
                <FieldGroup>
                  <form.AppField name="email" validators={{ onSubmit: every(required, email) }}>
                    {(field) => <field.TextField id="email" label="E-mail" type="email" autoComplete="username" />}
                  </form.AppField>
                  <form.AppField name="password" validators={{ onSubmit: required }}>
                    {(field) => (
                      <field.TextField
                        id="password"
                        label="Password"
                        type="password"
                        autoComplete="current-password"
                        error={signIn.isError ? errorText(signIn.error) : undefined}
                      />
                    )}
                  </form.AppField>
                  <Button type="submit" variant={session.provider ? "outline" : "default"} disabled={signIn.isPending}>
                    Sign in
                  </Button>
                  {session.sign_up && (
                    <FieldDescription className="text-center">
                      New here? <Link to="/sign-up">Sign up</Link>
                    </FieldDescription>
                  )}
                </FieldGroup>
              </Form>
            )}
            {session && !session.provider && !session.password_sign_in && (
              <p className="text-sm text-muted-foreground">
                No way to sign in is configured. Set an identity provider in the environment of the server.
              </p>
            )}
          </FieldGroup>
        </CardContent>
      </Card>
    </main>
  );
}
