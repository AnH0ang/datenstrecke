import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useMutation } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";

import { accountCreateMutation, errorText } from "@/shared/api";
import { email, every, Form, required, useAppForm } from "@/shared/form";
import { Button } from "@/shared/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/shared/ui/card";
import { FieldDescription, FieldError, FieldGroup } from "@/shared/ui/field";

const FIELDS = [
  { name: "name", label: t`Name`, type: "text", autoComplete: "name", check: required },
  { name: "email", label: t`E-mail`, type: "email", autoComplete: "username", check: every(required, email) },
  { name: "password", label: t`Password`, type: "password", autoComplete: "new-password", check: required },
] as const;

export function SignUpPage() {
  const signUp = useMutation({ ...accountCreateMutation(), onSuccess: () => window.location.assign("/") });
  const form = useAppForm({
    defaultValues: { name: "", email: "", password: "" },
    onSubmit: ({ value }) => signUp.mutate({ body: value }),
  });
  return (
    <main className="flex min-h-svh flex-col items-center justify-center paper gap-6 bg-background p-6">
      <Card className="w-full max-w-sm">
        <CardHeader>
          <CardTitle className="text-xl">
            <Trans>Sign up</Trans>
          </CardTitle>
          <CardDescription>
            <Trans>You see a project once somebody gives you a role in it.</Trans>
          </CardDescription>
        </CardHeader>
        <CardContent>
          <Form form={form}>
            <FieldGroup>
              {FIELDS.map(({ name, check, ...input }) => (
                <form.AppField key={name} name={name} validators={{ onSubmit: check }}>
                  {(field) => <field.TextField id={name} {...input} />}
                </form.AppField>
              ))}
              {signUp.isError && <FieldError>{errorText(signUp.error)}</FieldError>}
              <Button type="submit" disabled={signUp.isPending}>
                <Trans>Sign up</Trans>
              </Button>
              <FieldDescription className="text-center">
                <Trans>
                  Have an account? <Link to="/sign-in">Sign in</Link>
                </Trans>
              </FieldDescription>
            </FieldGroup>
          </Form>
        </CardContent>
      </Card>
    </main>
  );
}
