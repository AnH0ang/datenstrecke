import { Button } from "@datenstrecke/ui/components/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@datenstrecke/ui/components/card";
import { FieldDescription, FieldError, FieldGroup } from "@datenstrecke/ui/components/field";
import { useMutation } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";

import { accountCreateMutation, errorText } from "@/shared/api";
import { email, every, Form, required, useAppForm } from "@/shared/form";

const FIELDS = [
  { name: "name", label: "Name", type: "text", autoComplete: "name", check: required },
  { name: "email", label: "E-mail", type: "email", autoComplete: "username", check: every(required, email) },
  { name: "password", label: "Password", type: "password", autoComplete: "new-password", check: required },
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
          <CardTitle className="text-xl">Sign up</CardTitle>
          <CardDescription>You see a project once somebody gives you a role in it.</CardDescription>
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
                Sign up
              </Button>
              <FieldDescription className="text-center">
                Have an account? <Link to="/sign-in">Sign in</Link>
              </FieldDescription>
            </FieldGroup>
          </Form>
        </CardContent>
      </Card>
    </main>
  );
}
