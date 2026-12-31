import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useMutation } from "@tanstack/react-query";
import { Link, useLocation } from "@tanstack/react-router";

import { errorCode, errorText, passwordResetMutation } from "@/shared/api";
import { Form, required, useAppForm } from "@/shared/form";
import { Button } from "@datenstrecke/ui/components/button";
import { FieldDescription, FieldError, FieldGroup } from "@datenstrecke/ui/components/field";

import { Entrance } from "./Entrance";

/** Where the link for a new password leads. Its secret is behind the #, which a browser never sends anywhere. */
export function NewPasswordPage() {
  const secret = useLocation({ select: (location) => location.hash });
  const reset = useMutation({
    ...passwordResetMutation(),
    // A page load, because a session of this person in this browser has ended as well.
    onSuccess: () => window.location.assign("/sign-in?changed=true"),
  });
  const form = useAppForm({
    defaultValues: { password: "", revoke_tokens: false },
    onSubmit: ({ value }) => reset.mutate({ body: { ...value, secret } }),
  });
  const dead = !secret || errorCode(reset.error) === "dead_link";
  return (
    <Entrance title={t`Choose a new password`}>
      {dead ? (
        <FieldGroup>
          <FieldError>
            {secret ? errorText(reset.error) : t`This link is not complete. Copy all of it from the message.`}
          </FieldError>
          <FieldDescription className="text-center">
            <Link to="/forgot-password">
              <Trans>Ask for a new link</Trans>
            </Link>
          </FieldDescription>
        </FieldGroup>
      ) : (
        <Form form={form}>
          <FieldGroup>
            <form.AppField name="password" validators={{ onSubmit: required }}>
              {(field) => (
                <field.TextField
                  id="password"
                  label={t`New password`}
                  type="password"
                  autoComplete="new-password"
                  autoFocus
                  description={t`At least 8 characters. It signs you out everywhere.`}
                  error={reset.isError ? errorText(reset.error) : undefined}
                />
              )}
            </form.AppField>
            <form.AppField name="revoke_tokens">
              {(field) => (
                <field.CheckField
                  label={t`Also revoke all of my API tokens`}
                  description={t`They work without the password. Do this if somebody else may have one.`}
                />
              )}
            </form.AppField>
            <Button type="submit" disabled={reset.isPending}>
              <Trans>Change password</Trans>
            </Button>
          </FieldGroup>
        </Form>
      )}
    </Entrance>
  );
}
