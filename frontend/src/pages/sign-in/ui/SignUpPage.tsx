import { useMutation } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { useState } from "react";
import { toast } from "sonner";

import { useSession } from "@/entities/session";
import { errorText, signUpBeginMutation } from "@/shared/api";
import { email, every, Form, required, useAppForm } from "@/shared/form";
import { Button } from "@/shared/ui/button";
import { FieldDescription, FieldGroup, FieldSeparator } from "@/shared/ui/field";

import { Entrance } from "./Entrance";
import { LinkSent } from "./LinkSent";
import { ProviderButtons } from "./ProviderButtons";

/** The first step to an account: a provider, or an address. The link in the mail leads to the `SignUpConfirmPage`. */
export function SignUpPage() {
  const { data: session } = useSession();
  const providers = session?.providers.filter((provider) => provider.sign_up) ?? [];
  const open = session && (session.sign_up || providers.length > 0);
  const [sentTo, setSentTo] = useState("");
  const begin = useMutation({ ...signUpBeginMutation(), onSuccess: (_, { body }) => setSentTo(body.email) });
  const error = begin.isError ? errorText(begin.error) : undefined;
  const form = useAppForm({
    defaultValues: { email: "" },
    onSubmit: ({ value }) => begin.mutate({ body: value }),
  });
  if (sentTo)
    return (
      <LinkSent
        pending={begin.isPending}
        error={error}
        onAgain={() => begin.mutate({ body: { email: sentTo } }, { onSuccess: () => toast.success("Sent again") })}
        onRestart={() => setSentTo("")}
      >
        A link is on its way to <b>{sentTo}</b>. Open it to choose a password. It works for one day.
      </LinkSent>
    );
  return (
    <Entrance
      title="Sign up"
      description={
        open &&
        (session.sign_up_projects
          ? "Look around in a demo project, or start with your own data."
          : "You see a project once somebody gives you a role in it.")
      }
    >
      <FieldGroup>
        {providers.length > 0 && <ProviderButtons providers={providers} to="/" />}
        {providers.length > 0 && session?.sign_up && <FieldSeparator>or</FieldSeparator>}
        {session?.sign_up && (
          <Form form={form}>
            <FieldGroup>
              <form.AppField name="email" validators={{ onSubmit: every(required, email) }}>
                {(field) => (
                  <field.TextField
                    id="email"
                    label="E-mail"
                    type="email"
                    autoComplete="username"
                    autoFocus
                    description="You get a link that shows that the address is yours."
                    error={error}
                  />
                )}
              </form.AppField>
              <Button type="submit" disabled={begin.isPending}>
                Go on
              </Button>
            </FieldGroup>
          </Form>
        )}
        {session && !open && (
          <p className="text-sm">
            You need an invitation here. Ask an administrator, or somebody who can add members to a project.
          </p>
        )}
        <FieldDescription className="text-center">
          Have an account? <Link to="/sign-in">Sign in</Link>
        </FieldDescription>
      </FieldGroup>
    </Entrance>
  );
}
