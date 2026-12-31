import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import type { ReactNode } from "react";

import { Button } from "@datenstrecke/ui/components/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@datenstrecke/ui/components/dialog";

import { identifier } from "./checks";
import { Form } from "./Form";
import { useAppForm } from "./use-app-form";

type NameProps = {
  onClose: () => void;
  title: string;
  description?: ReactNode;
  initial?: string;
  taken: string[];
  action: string;
  /** Shows what the new name touches. */
  effect?: (name: string) => ReactNode;
  onSubmit: (name: string) => void;
  free?: boolean;
};

/** Asks for one name, such as that of a node, a group or a flow. */
export const NameDialog = ({ open, ...props }: NameProps & { open: boolean }) => (
  <Dialog open={open} onOpenChange={(next) => !next && props.onClose()}>
    <DialogContent>
      <NameForm {...props} />
    </DialogContent>
  </Dialog>
);

/** It is there only while the dialog is open, so it starts with the initial name every time. */
function NameForm({ onClose, title, description, initial = "", taken, action, effect, onSubmit, free }: NameProps) {
  const form = useAppForm({
    defaultValues: { name: initial },
    onSubmit: ({ value }) => {
      onSubmit(value.name.trim());
      onClose();
    },
  });
  const check = ({ value }: { value: string }) => {
    if (value === initial) return undefined;
    if (taken.includes(value)) return t`${value} is already used`;
    return free ? undefined : identifier({ value });
  };
  return (
    <Form form={form} className="grid gap-6">
      <DialogHeader>
        <DialogTitle>{title}</DialogTitle>
        {description && <DialogDescription>{description}</DialogDescription>}
      </DialogHeader>
      <form.AppField name="name" validators={{ onChange: check }}>
        {(field) => (
          <field.TextField
            id="new-name"
            label={t`Name`}
            autoFocus
            onFocus={(event) => event.target.select()}
            className="font-mono"
          />
        )}
      </form.AppField>
      {effect && <form.Subscribe selector={(state) => state.values.name}>{(name) => effect(name)}</form.Subscribe>}
      <DialogFooter>
        <Button type="button" variant="outline" onClick={onClose}>
          <Trans>Cancel</Trans>
        </Button>
        <form.Subscribe
          selector={({ values, canSubmit }) => canSubmit && values.name.trim() !== "" && values.name !== initial}
        >
          {(ready) => (
            <Button type="submit" disabled={!ready}>
              {action}
            </Button>
          )}
        </form.Subscribe>
      </DialogFooter>
    </Form>
  );
}
