import { useMutation } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";

import { useSession } from "@/entities/session";
import { accountCreateMutation, errorText } from "@/shared/api";
import { email, every, Form, required, useAppForm } from "@/shared/form";
import { Button } from "@/shared/ui/button";
import { FieldDescription, FieldError, FieldGroup } from "@/shared/ui/field";

import { Entrance } from "./Entrance";

const FIELDS = [
  { name: "name", label: "Name", type: "text", autoComplete: "name", check: required },
  { name: "email", label: "E-mail", type: "email", autoComplete: "username", check: every(required, email) },
  { name: "password", label: "Password", type: "password", autoComplete: "new-password", check: required },
] as const;

export function SignUpPage() {
  const { data: session } = useSession();
  const signUp = useMutation({ ...accountCreateMutation(), onSuccess: () => window.location.assign("/") });
  const form = useAppForm({
    defaultValues: { name: "", email: "", password: "" },
    onSubmit: ({ value }) => signUp.mutate({ body: value }),
  });
  return (
    <Entrance
      title="Sign up"
      description={
        session?.sign_up_projects
          ? "Look around in a demo project, or start with your own data."
          : "You see a project once somebody gives you a role in it."
      }
    >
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
    </Entrance>
  );
}
