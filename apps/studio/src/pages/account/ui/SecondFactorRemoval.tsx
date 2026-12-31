import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useMutation } from "@tanstack/react-query";
import { toast } from "sonner";

import { errorText, secondFactorRemoveMutation } from "@/shared/api";
import { Form, required, useAppForm } from "@/shared/form";
import { Button } from "@datenstrecke/ui/components/button";
import { DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@datenstrecke/ui/components/dialog";

export function SecondFactorRemoval({ onClose }: { onClose: () => void }) {
  const remove = useMutation({
    ...secondFactorRemoveMutation(),
    onSuccess: () => {
      toast.success(t`The second factor is off`);
      onClose();
    },
  });
  const form = useAppForm({
    defaultValues: { code: "" },
    onSubmit: ({ value }) => remove.mutate({ body: value }),
  });
  return (
    <Form form={form} className="grid gap-6">
      <DialogHeader>
        <DialogTitle>
          <Trans>Turn off the second factor?</Trans>
        </DialogTitle>
        <DialogDescription>
          <Trans>Your password alone is then enough to sign in.</Trans>
        </DialogDescription>
      </DialogHeader>
      <form.AppField name="code" validators={{ onSubmit: required }}>
        {(field) => (
          <field.TextField
            id="factor-code"
            label={t`Code`}
            autoComplete="one-time-code"
            className="font-mono"
            description={t`From your authenticator app, or one of your recovery codes`}
            error={remove.isError ? errorText(remove.error) : undefined}
          />
        )}
      </form.AppField>
      <DialogFooter>
        <Button type="button" variant="outline" onClick={onClose}>
          <Trans>Cancel</Trans>
        </Button>
        <Button type="submit" variant="destructive" disabled={remove.isPending}>
          <Trans>Turn off</Trans>
        </Button>
      </DialogFooter>
    </Form>
  );
}
