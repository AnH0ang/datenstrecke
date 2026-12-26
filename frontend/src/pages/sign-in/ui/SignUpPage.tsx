import { useMutation } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { useState } from "react";

import { accountCreateMutation, errorText } from "@/shared/api";
import { Button } from "@/shared/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/shared/ui/card";
import { Field, FieldDescription, FieldError, FieldGroup, FieldLabel } from "@/shared/ui/field";
import { Input } from "@/shared/ui/input";

const FIELDS = [
  { name: "name", label: "Name", type: "text", autoComplete: "name" },
  { name: "email", label: "E-mail", type: "email", autoComplete: "username" },
  { name: "password", label: "Password", type: "password", autoComplete: "new-password" },
] as const;

export function SignUpPage() {
  const [values, setValues] = useState({ name: "", email: "", password: "" });
  const signUp = useMutation({ ...accountCreateMutation(), onSuccess: () => window.location.assign("/") });
  return (
    <main className="flex min-h-svh flex-col items-center justify-center paper gap-6 bg-background p-6">
      <Card className="w-full max-w-sm">
        <CardHeader>
          <CardTitle className="text-xl">Sign up</CardTitle>
          <CardDescription>You see a project once somebody gives you a role in it.</CardDescription>
        </CardHeader>
        <CardContent>
          <form
            onSubmit={(event) => {
              event.preventDefault();
              signUp.mutate({ body: values });
            }}
          >
            <FieldGroup>
              {FIELDS.map(({ name, label, ...input }) => (
                <Field key={name}>
                  <FieldLabel htmlFor={name}>{label}</FieldLabel>
                  <Input
                    id={name}
                    required
                    value={values[name]}
                    onChange={(event) => setValues({ ...values, [name]: event.target.value })}
                    {...input}
                  />
                </Field>
              ))}
              {signUp.isError && <FieldError>{errorText(signUp.error)}</FieldError>}
              <Button type="submit" disabled={signUp.isPending}>
                Sign up
              </Button>
              <FieldDescription className="text-center">
                Have an account? <Link to="/sign-in">Sign in</Link>
              </FieldDescription>
            </FieldGroup>
          </form>
        </CardContent>
      </Card>
    </main>
  );
}
