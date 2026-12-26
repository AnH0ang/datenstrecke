import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Link, useSearch } from "@tanstack/react-router";
import { useState } from "react";

import { useSession } from "@/entities/session";
import { errorText, sessionCreateMutation, sessionGetQueryKey } from "@/shared/api";
import { Button } from "@/shared/ui/button";
import { Field, FieldDescription, FieldError, FieldGroup, FieldLabel, FieldSeparator } from "@/shared/ui/field";
import { Input } from "@/shared/ui/input";

import { Frame } from "./Frame";

const csrf = () => /csrftoken=([^;]+)/.exec(document.cookie)?.[1] ?? "";

/** Why the provider let nobody in. The server names the problem in the address. */
const PROBLEMS = new Map([
  ["cancelled", "The sign-in was cancelled."],
  ["inactive", "This account is switched off."],
  ["no_address", "Your account at the provider has no e-mail address, and you need one here."],
  [
    "address_taken",
    "There is an account with your address already, and the provider does not say that the address is verified. Ask an administrator.",
  ],
]);

export function SignInPage() {
  const { to, problem } = useSearch({ from: "/sign-in" });
  const { data: session } = useSession();
  const client = useQueryClient();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const signIn = useMutation({
    ...sessionCreateMutation(),
    onSuccess: async () => {
      await client.invalidateQueries({ queryKey: sessionGetQueryKey() });
      window.location.assign(to ?? "/");
    },
  });
  return (
    <Frame title="Sign in">
      <FieldGroup>
        {problem && <FieldError>{PROBLEMS.get(problem) ?? "The sign-in did not work. Try it again."}</FieldError>}
        {session?.provider && (
          // The provider's flow is a page load, not a request of the Studio.
          <form method="post" action={`/accounts/oidc/oidc/login/?next=${encodeURIComponent(to ?? "/")}`}>
            <input type="hidden" name="csrfmiddlewaretoken" value={csrf()} />
            <Button type="submit" className="w-full">
              Continue with {session.provider}
            </Button>
          </form>
        )}
        {session?.provider && session.password_sign_in && <FieldSeparator>or</FieldSeparator>}
        {session?.password_sign_in && (
          <form
            onSubmit={(event) => {
              event.preventDefault();
              signIn.mutate({ body: { email, password } });
            }}
          >
            <FieldGroup>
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
              <Field data-invalid={signIn.isError}>
                <FieldLabel htmlFor="password">Password</FieldLabel>
                <Input
                  id="password"
                  type="password"
                  autoComplete="current-password"
                  required
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                  aria-invalid={signIn.isError}
                />
                {signIn.isError && <FieldError>{errorText(signIn.error)}</FieldError>}
              </Field>
              <Button type="submit" variant={session.provider ? "outline" : "default"} disabled={signIn.isPending}>
                Sign in
              </Button>
              {session.sign_up && (
                <FieldDescription className="text-center">
                  New here?{" "}
                  <Link to="/sign-up" search={to ? { to } : {}}>
                    Sign up
                  </Link>
                </FieldDescription>
              )}
            </FieldGroup>
          </form>
        )}
        {session && !session.provider && !session.password_sign_in && (
          <p className="text-sm text-muted-foreground">
            No way to sign in is configured. Set an identity provider in the environment of the server.
          </p>
        )}
      </FieldGroup>
    </Frame>
  );
}
