import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useMutation } from "@tanstack/react-query";
import { CopyIcon } from "lucide-react";
import { toast } from "sonner";

import { errorCode, errorText, type SecondFactorBeginOutput, secondFactorConfirmMutation } from "@/shared/api";
import { Form, required, useAppForm } from "@/shared/form";
import { CopyField, ErrorState, Loading } from "@/shared/kit";
import { Alert, AlertDescription, AlertTitle } from "@datenstrecke/ui/components/alert";
import { Button } from "@datenstrecke/ui/components/button";
import { DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@datenstrecke/ui/components/dialog";
import { FieldGroup } from "@datenstrecke/ui/components/field";

type Props = {
  /** The new key, once the server has made it. */
  begun: { data: SecondFactorBeginOutput | undefined; error: unknown };
  onClose: () => void;
};

/** Shows the key to an app, takes a first code, and then shows the recovery codes once. */
export function SecondFactorSetup({ begun, onClose }: Props) {
  const confirm = useMutation(secondFactorConfirmMutation());
  const form = useAppForm({
    defaultValues: { code: "", password: "", revoke_tokens: false },
    onSubmit: ({ value }) => confirm.mutate({ body: value }),
  });
  if (confirm.data) return <RecoveryCodes codes={confirm.data.recovery_codes} onClose={onClose} />;
  const wrong = errorCode(confirm.error) === "wrong_credentials";
  const problem = confirm.isError ? errorText(confirm.error) : undefined;
  return (
    <Form form={form} className="grid gap-6">
      <DialogHeader>
        <DialogTitle>
          <Trans>Set up a second factor</Trans>
        </DialogTitle>
        <DialogDescription>
          <Trans>
            Scan the picture with an authenticator app, such as the one of your password manager. Then enter the code
            that the app shows.
          </Trans>
        </DialogDescription>
      </DialogHeader>
      {begun.error ? (
        <ErrorState error={begun.error} />
      ) : begun.data ? (
        <FieldGroup>
          {/* On white in every theme, because some cameras read nothing else. */}
          <img
            src={begun.data.picture}
            alt={t`QR code with the key`}
            className="mx-auto size-48 rounded-md border bg-white"
          />
          <CopyField id="factor-key" label={t`Or enter this key`} text={begun.data.key} />
          <form.AppField name="code" validators={{ onSubmit: required }}>
            {(field) => (
              <field.TextField
                id="factor-code"
                label={t`Code of the app`}
                inputMode="numeric"
                autoComplete="one-time-code"
                className="font-mono"
                error={wrong ? undefined : problem}
              />
            )}
          </form.AppField>
          <form.AppField name="password" validators={{ onSubmit: required }}>
            {(field) => (
              <field.TextField
                id="factor-password"
                label={t`Your password`}
                type="password"
                autoComplete="current-password"
                description={t`This signs you out in every other browser.`}
                error={wrong ? problem : undefined}
              />
            )}
          </form.AppField>
          <form.AppField name="revoke_tokens">
            {(field) => (
              <field.CheckField
                label={t`Also revoke all of my API tokens`}
                description={t`They work without a code. Do this if somebody else may have one.`}
              />
            )}
          </form.AppField>
        </FieldGroup>
      ) : (
        <Loading rows={4} />
      )}
      <DialogFooter>
        <Button type="button" variant="outline" onClick={onClose}>
          <Trans>Cancel</Trans>
        </Button>
        <Button type="submit" disabled={!begun.data || confirm.isPending}>
          <Trans>Turn on</Trans>
        </Button>
      </DialogFooter>
    </Form>
  );
}

function RecoveryCodes({ codes, onClose }: { codes: string[]; onClose: () => void }) {
  return (
    <>
      <DialogHeader>
        <DialogTitle>
          <Trans>Your recovery codes</Trans>
        </DialogTitle>
        <DialogDescription>
          <Trans>
            Each one signs you in once when you don't have your phone. Keep them where you find them without it.
          </Trans>
        </DialogDescription>
      </DialogHeader>
      <Alert>
        <AlertTitle>
          <Trans>Save them now</Trans>
        </AlertTitle>
        <AlertDescription>
          <Trans>They cannot be shown again. The second factor is on.</Trans>
        </AlertDescription>
      </Alert>
      <ul className="grid grid-cols-2 gap-x-6 gap-y-1 rounded-md border bg-secondary-background p-4 font-mono text-sm">
        {codes.map((code) => (
          <li key={code}>{code}</li>
        ))}
      </ul>
      <DialogFooter>
        <Button
          variant="outline"
          onClick={() => {
            void navigator.clipboard.writeText(codes.join("\n"));
            toast.success(t`Copied`);
          }}
        >
          <CopyIcon /> <Trans>Copy all</Trans>
        </Button>
        <Button onClick={onClose}>
          <Trans>I have saved them</Trans>
        </Button>
      </DialogFooter>
    </>
  );
}
