import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useMutation } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { useState } from "react";
import { toast } from "sonner";

import { useSession } from "@/entities/session";
import { errorText, passwordForgetMutation } from "@/shared/api";
import { email, every, Form, required, useAppForm } from "@/shared/form";
import { Button } from "@datenstrecke/ui/components/button";
import { FieldDescription, FieldGroup } from "@datenstrecke/ui/components/field";

import { Entrance } from "./Entrance";
import { LinkSent } from "./LinkSent";
import { useCaptcha } from "./use-captcha";

export function ForgotPasswordPage() {
  const { data: session } = useSession();
  const [sentTo, setSentTo] = useState("");
  const captcha = useCaptcha();
  const forget = useMutation({
    ...passwordForgetMutation(),
    onSuccess: (_, { body }) => setSentTo(body.email),
    onSettled: captcha.renew,
  });
  const error = forget.isError ? errorText(forget.error) : undefined;
  const form = useAppForm({
    defaultValues: { email: "" },
    onSubmit: ({ value }) => forget.mutate({ body: { ...value, captcha: captcha.answer } }),
  });
  if (sentTo)
    return (
      <LinkSent
        pending={forget.isPending || !captcha.ready}
        error={error}
        extra={captcha.widget}
        onAgain={() =>
          forget.mutate(
            { body: { email: sentTo, captcha: captcha.answer } },
            { onSuccess: () => toast.success(t`Sent again`) },
          )
        }
        onRestart={() => setSentTo("")}
      >
        <Trans>
          If <b>{sentTo}</b> has an account with a password, a link is on its way there. It works for one hour.
        </Trans>
      </LinkSent>
    );
  return (
    <Entrance title={t`Forgot your password?`}>
      <FieldGroup>
        {session?.password_reset && (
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
                    description={t`You get a link with which you choose a new one.`}
                    error={error}
                  />
                )}
              </form.AppField>
              {captcha.widget}
              <Button type="submit" disabled={forget.isPending || !captcha.ready}>
                <Trans>Send the link</Trans>
              </Button>
            </FieldGroup>
          </Form>
        )}
        {session && !session.password_reset && (
          <p className="text-sm">
            {session.password_sign_in
              ? t`This installation sends no e-mail. Ask an administrator for a new password.`
              : t`Nobody has a password here. If you forgot the one of the provider that you sign in with, choose a new one there.`}
          </p>
        )}
        <FieldDescription className="text-center">
          <Link to="/sign-in">
            <Trans>Back to the sign-in</Trans>
          </Link>
        </FieldDescription>
      </FieldGroup>
    </Entrance>
  );
}
