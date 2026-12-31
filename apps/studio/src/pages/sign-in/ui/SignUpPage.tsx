import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useMutation } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { useState } from "react";
import { toast } from "sonner";

import { useSession } from "@/entities/session";
import { errorText, signUpBeginMutation } from "@/shared/api";
import { email, every, Form, required, useAppForm } from "@/shared/form";
import { Button } from "@datenstrecke/ui/components/button";
import { FieldDescription, FieldGroup, FieldSeparator } from "@datenstrecke/ui/components/field";

import { Entrance } from "./Entrance";
import { LinkSent } from "./LinkSent";
import { ProviderButtons } from "./ProviderButtons";
import { useCaptcha } from "./use-captcha";

/** The first step to an account: a provider, or an address. The link in the mail leads to the `SignUpConfirmPage`. */
export function SignUpPage() {
  const { data: session } = useSession();
  const providers = session?.providers.filter((provider) => provider.sign_up) ?? [];
  const open = session && (session.sign_up || providers.length > 0);
  const [sentTo, setSentTo] = useState("");
  const captcha = useCaptcha();
  const begin = useMutation({
    ...signUpBeginMutation(),
    onSuccess: (_, { body }) => setSentTo(body.email),
    onSettled: captcha.renew,
  });
  const error = begin.isError ? errorText(begin.error) : undefined;
  const form = useAppForm({
    defaultValues: { email: "" },
    onSubmit: ({ value }) => begin.mutate({ body: { ...value, captcha: captcha.answer } }),
  });
  if (sentTo)
    return (
      <LinkSent
        pending={begin.isPending || !captcha.ready}
        error={error}
        extra={captcha.widget}
        onAgain={() =>
          begin.mutate(
            { body: { email: sentTo, captcha: captcha.answer } },
            { onSuccess: () => toast.success(t`Sent again`) },
          )
        }
        onRestart={() => setSentTo("")}
      >
        <Trans>
          A link is on its way to <b>{sentTo}</b>. Open it to choose a password. It works for one day.
        </Trans>
      </LinkSent>
    );
  return (
    <Entrance
      title={t`Sign up`}
      description={
        open &&
        (session.sign_up_projects
          ? t`Look around in a demo project, or start with your own data.`
          : t`You see a project once somebody gives you a role in it.`)
      }
    >
      <FieldGroup>
        {providers.length > 0 && <ProviderButtons providers={providers} to="/" />}
        {providers.length > 0 && session?.sign_up && (
          <FieldSeparator>
            <Trans>or</Trans>
          </FieldSeparator>
        )}
        {session?.sign_up && (
          <Form form={form}>
            <FieldGroup>
              <form.AppField name="email" validators={{ onSubmit: every(required, email) }}>
                {(field) => (
                  <field.TextField
                    id="email"
                    label={t`E-mail`}
                    type="email"
                    autoComplete="username"
                    autoFocus
                    description={t`You get a link that shows that the address is yours.`}
                    error={error}
                  />
                )}
              </form.AppField>
              {captcha.widget}
              <Button type="submit" disabled={begin.isPending || !captcha.ready}>
                <Trans>Go on</Trans>
              </Button>
            </FieldGroup>
          </Form>
        )}
        {session && !open && (
          <p className="text-sm">
            <Trans>
              You need an invitation here. Ask an administrator, or somebody who can add members to a project.
            </Trans>
          </p>
        )}
        <FieldDescription className="text-center">
          <Trans>
            Have an account? <Link to="/sign-in">Sign in</Link>
          </Trans>
        </FieldDescription>
      </FieldGroup>
    </Entrance>
  );
}
