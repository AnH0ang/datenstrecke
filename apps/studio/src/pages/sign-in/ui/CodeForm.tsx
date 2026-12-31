import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useMutation } from "@tanstack/react-query";
import { TriangleAlertIcon } from "lucide-react";

import { errorCode, errorText, sessionConfirmMutation } from "@/shared/api";
import { Form, required, useAppForm } from "@/shared/form";
import { Alert, AlertDescription, AlertTitle } from "@datenstrecke/ui/components/alert";
import { Button } from "@datenstrecke/ui/components/button";
import { FieldGroup } from "@datenstrecke/ui/components/field";

type Props = { onSignedIn: () => void; onRestart: () => void };

/** The second step of a sign-in with a password. */
export function CodeForm({ onSignedIn, onRestart }: Props) {
  const confirm = useMutation({
    ...sessionConfirmMutation(),
    onSuccess: ({ wrong_codes }) => {
      if (!wrong_codes) onSignedIn();
    },
  });
  const form = useAppForm({
    defaultValues: { code: "" },
    onSubmit: ({ value }) => confirm.mutate({ body: value }),
  });
  if (confirm.data?.wrong_codes)
    return (
      <div className="flex flex-col gap-7">
        <Alert variant="destructive">
          <TriangleAlertIcon />
          <AlertTitle>
            <Trans>Was that you?</Trans>
          </AlertTitle>
          <AlertDescription>
            <Trans>
              Since you signed in last, somebody has entered your password and then {confirm.data.wrong_codes} wrong
              codes. If it wasn't you, change your password now, on the Account page.
            </Trans>
          </AlertDescription>
        </Alert>
        <Button onClick={onSignedIn}>
          <Trans>Go on</Trans>
        </Button>
      </div>
    );
  const over = errorCode(confirm.error) === "start_again";
  return (
    <Form form={form}>
      <FieldGroup>
        <form.AppField name="code" validators={{ onSubmit: required }}>
          {(field) => (
            <field.TextField
              id="code"
              label={t`Code`}
              autoComplete="one-time-code"
              autoCapitalize="none"
              spellCheck={false}
              autoFocus
              className="font-mono"
              description={t`From your authenticator app, or one of your recovery codes`}
              error={confirm.isError ? errorText(confirm.error) : undefined}
            />
          )}
        </form.AppField>
        {!over && (
          <Button type="submit" disabled={confirm.isPending}>
            <Trans>Sign in</Trans>
          </Button>
        )}
        <Button type="button" variant={over ? "default" : "outline"} onClick={onRestart}>
          <Trans>Start again</Trans>
        </Button>
      </FieldGroup>
    </Form>
  );
}
