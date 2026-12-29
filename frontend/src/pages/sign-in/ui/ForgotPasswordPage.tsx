import { useMutation } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";

import { useSession } from "@/entities/session";
import { errorText, passwordForgetMutation } from "@/shared/api";
import { email, every, Form, required, useAppForm } from "@/shared/form";
import { Button } from "@/shared/ui/button";
import { FieldDescription, FieldGroup } from "@/shared/ui/field";

import { Entrance } from "./Entrance";

export function ForgotPasswordPage() {
  const { data: session } = useSession();
  const forget = useMutation(passwordForgetMutation());
  const form = useAppForm({
    defaultValues: { email: "" },
    onSubmit: ({ value }) => forget.mutate({ body: value }),
  });
  return (
    <Entrance title="Forgot your password?">
      <FieldGroup>
        {session && !session.password_reset ? (
          <p className="text-sm">This installation sends no e-mail. Ask an administrator for a new password.</p>
        ) : forget.isSuccess ? (
          <p className="text-sm">
            If <b>{forget.variables.body.email}</b> has an account with a password, a link is on its way there. It works
            for one hour.
          </p>
        ) : (
          <Form form={form}>
            <FieldGroup>
              <form.AppField name="email" validators={{ onSubmit: every(required, email) }}>
                {(field) => (
                  <field.TextField
                    id="email"
                    label="E-mail"
                    type="email"
                    autoComplete="username"
                    description="You get a link with which you choose a new one."
                    error={forget.isError ? errorText(forget.error) : undefined}
                  />
                )}
              </form.AppField>
              <Button type="submit" disabled={forget.isPending}>
                Send the link
              </Button>
            </FieldGroup>
          </Form>
        )}
        <FieldDescription className="text-center">
          <Link to="/sign-in">Back to the sign-in</Link>
        </FieldDescription>
      </FieldGroup>
    </Entrance>
  );
}
