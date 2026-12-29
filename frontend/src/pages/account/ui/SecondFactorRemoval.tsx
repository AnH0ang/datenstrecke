import { useMutation } from "@tanstack/react-query";
import { toast } from "sonner";

import { errorText, secondFactorRemoveMutation } from "@/shared/api";
import { Form, required, useAppForm } from "@/shared/form";
import { Button } from "@/shared/ui/button";
import { DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/shared/ui/dialog";

export function SecondFactorRemoval({ onClose }: { onClose: () => void }) {
  const remove = useMutation({
    ...secondFactorRemoveMutation(),
    onSuccess: () => {
      toast.success("The second factor is off");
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
        <DialogTitle>Turn off the second factor?</DialogTitle>
        <DialogDescription>Your password alone is then enough to sign in.</DialogDescription>
      </DialogHeader>
      <form.AppField name="code" validators={{ onSubmit: required }}>
        {(field) => (
          <field.TextField
            id="factor-code"
            label="Code"
            autoComplete="one-time-code"
            className="font-mono"
            description="From your authenticator app, or one of your recovery codes"
            error={remove.isError ? errorText(remove.error) : undefined}
          />
        )}
      </form.AppField>
      <DialogFooter>
        <Button type="button" variant="outline" onClick={onClose}>
          Cancel
        </Button>
        <Button type="submit" variant="destructive" disabled={remove.isPending}>
          Turn off
        </Button>
      </DialogFooter>
    </Form>
  );
}
