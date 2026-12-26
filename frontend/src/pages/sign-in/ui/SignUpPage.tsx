import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Link, useSearch } from "@tanstack/react-router";
import { useState } from "react";

import { accountCreateMutation, errorText, sessionGetQueryKey } from "@/shared/api";
import { Button } from "@/shared/ui/button";
import { Field, FieldDescription, FieldError, FieldGroup, FieldLabel } from "@/shared/ui/field";
import { Input } from "@/shared/ui/input";

import { Frame } from "./Frame";

/** The server checks the password too, and against more than its length. */
const LENGTH = 12;

export function SignUpPage() {
  const { to } = useSearch({ from: "/sign-up" });
  const client = useQueryClient();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const signUp = useMutation({
    ...accountCreateMutation(),
    onSuccess: async () => {
      await client.invalidateQueries({ queryKey: sessionGetQueryKey() });
      window.location.assign(to ?? "/");
    },
  });
  return (
    <Frame title="Sign up">
      <form
        onSubmit={(event) => {
          event.preventDefault();
          signUp.mutate({ body: { name, email, password } });
        }}
      >
        <FieldGroup>
          <Field>
            <FieldLabel htmlFor="name">Name</FieldLabel>
            <Input
              id="name"
              autoComplete="name"
              required
              value={name}
              onChange={(event) => setName(event.target.value)}
            />
          </Field>
          <Field>
            <FieldLabel htmlFor="email">E-mail</FieldLabel>
            <Input
              id="email"
              type="email"
              autoComplete="username"
              required
              value={email}
              onChange={(event) => setEmail(event.target.value)}
            />
          </Field>
          <Field>
            <FieldLabel htmlFor="password">Password</FieldLabel>
            <Input
              id="password"
              type="password"
              autoComplete="new-password"
              required
              minLength={LENGTH}
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              aria-describedby="password-hint"
            />
            <FieldDescription id="password-hint">At least {LENGTH} characters</FieldDescription>
          </Field>
          {signUp.isError && <FieldError>{errorText(signUp.error)}</FieldError>}
          <Button type="submit" disabled={signUp.isPending}>
            Sign up
          </Button>
          <FieldDescription className="text-center">
            Have an account?{" "}
            <Link to="/sign-in" search={to ? { to } : {}}>
              Sign in
            </Link>
          </FieldDescription>
        </FieldGroup>
      </form>
    </Frame>
  );
}
