import { type ReactNode, useEffect, useState } from "react";

import { Button } from "@/shared/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/shared/ui/dialog";
import { Field, FieldError, FieldLabel } from "@/shared/ui/field";
import { Input } from "@/shared/ui/input";

type Props = {
  open: boolean;
  onClose: () => void;
  title: ReactNode;
  description?: ReactNode;
  initial?: string;
  taken: string[];
  action: string;
  /** Shows what the new name touches. */
  effect?: (name: string) => ReactNode;
  onSubmit: (name: string) => void;
  free?: boolean;
};

const NAME = /^[a-z][a-z0-9_]*$/;

/** Asks for one name: of a node, a group or a flow. */
export function NameDialog({
  open,
  onClose,
  title,
  description,
  initial = "",
  taken,
  action,
  effect,
  onSubmit,
  free,
}: Props) {
  const [name, setName] = useState(initial);
  useEffect(() => {
    if (open) setName(initial);
  }, [open, initial]);
  const problem =
    !name || name === initial
      ? ""
      : taken.includes(name)
        ? `${name} is already used`
        : !free && !NAME.test(name)
          ? "Use lower-case letters, digits and _"
          : "";
  return (
    <Dialog open={open} onOpenChange={(next) => !next && onClose()}>
      <DialogContent>
        <form
          className="grid gap-6"
          onSubmit={(event) => {
            event.preventDefault();
            onSubmit(name.trim());
            onClose();
          }}
        >
          <DialogHeader>
            <DialogTitle>{title}</DialogTitle>
            {description && <DialogDescription>{description}</DialogDescription>}
          </DialogHeader>
          <Field data-invalid={problem !== ""}>
            <FieldLabel htmlFor="new-name">Name</FieldLabel>
            <Input
              id="new-name"
              autoFocus
              value={name}
              onChange={(event) => setName(event.target.value)}
              onFocus={(event) => event.target.select()}
              className="font-mono"
            />
            {problem && <FieldError>{problem}</FieldError>}
          </Field>
          {effect?.(name)}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" disabled={!name.trim() || name === initial || problem !== ""}>
              {action}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
