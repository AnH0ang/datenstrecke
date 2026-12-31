import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { toast } from "sonner";

import { errorCode, errorText, passwordChangeMutation } from "@/shared/api";
import { Form, required, useAppForm } from "@/shared/form";
import { Button } from "@datenstrecke/ui/components/button";
import { Card, CardAction, CardDescription, CardHeader, CardTitle } from "@datenstrecke/ui/components/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@datenstrecke/ui/components/dialog";
import { FieldGroup } from "@datenstrecke/ui/components/field";

export function PasswordCard() {
  const [open, setOpen] = useState(false);
  return (
    <Card className="py-5">
      <CardHeader className="px-5">
        <CardTitle>
          <Trans>Password</Trans>
        </CardTitle>
        <CardDescription>
          <Trans>A new one signs you out everywhere else. Your tokens go on working.</Trans>
        </CardDescription>
        <CardAction>
          <Button size="sm" variant="outline" onClick={() => setOpen(true)}>
            <Trans>Change password</Trans>
          </Button>
        </CardAction>
      </CardHeader>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent>
          <PasswordForm onClose={() => setOpen(false)} />
        </DialogContent>
      </Dialog>
    </Card>
  );
}

/** It is there only while the dialog is open, so no password stays in it. */
function PasswordForm({ onClose }: { onClose: () => void }) {
  const change = useMutation({
    ...passwordChangeMutation(),
    onSuccess: () => {
      toast.success(t`Your password is changed`, { description: t`Every other session has ended.` });
      onClose();
    },
  });
  const form = useAppForm({
    defaultValues: { current: "", password: "" },
    onSubmit: ({ value }) => change.mutate({ body: value }),
  });
  const wrong = errorCode(change.error) === "wrong_credentials";
  const problem = change.isError ? errorText(change.error) : undefined;
  return (
    <Form form={form} className="grid gap-6">
      <DialogHeader>
        <DialogTitle>
          <Trans>Change password</Trans>
        </DialogTitle>
        <DialogDescription>
          <Trans>This signs you out in every other browser.</Trans>
        </DialogDescription>
      </DialogHeader>
      <FieldGroup>
        <form.AppField name="current" validators={{ onSubmit: required }}>
          {(field) => (
            <field.TextField
              id="current-password"
              label={t`Current password`}
              type="password"
              autoComplete="current-password"
              error={wrong ? problem : undefined}
            />
          )}
        </form.AppField>
        <form.AppField name="password" validators={{ onSubmit: required }}>
          {(field) => (
            <field.TextField
              id="new-password"
              label={t`New password`}
              type="password"
              autoComplete="new-password"
              description={t`At least 8 characters`}
              error={wrong ? undefined : problem}
            />
          )}
        </form.AppField>
      </FieldGroup>
      <DialogFooter>
        <Button type="button" variant="outline" onClick={onClose}>
          <Trans>Cancel</Trans>
        </Button>
        <Button type="submit" disabled={change.isPending}>
          <Trans>Change password</Trans>
        </Button>
      </DialogFooter>
    </Form>
  );
}
