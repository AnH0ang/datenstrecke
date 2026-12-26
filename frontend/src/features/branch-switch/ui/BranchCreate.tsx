import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";
import { useState } from "react";
import { toast } from "sonner";

import { useEnvironment } from "@/entities/environment";
import { branchCreateMutation, branchListQueryKey, errorText } from "@/shared/api";
import { Button } from "@/shared/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/shared/ui/dialog";
import { Field, FieldDescription, FieldError, FieldLabel } from "@/shared/ui/field";
import { Input } from "@/shared/ui/input";

type Props = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  start?: string;
  suggestion?: string;
  onCreated?: (name: string) => void;
};

/** A branch is the sandbox: it gets its own environment and starts with what its origin holds. */
export function BranchCreate({ open, onOpenChange, start = "main", suggestion = "", onCreated }: Props) {
  const { project, path } = useEnvironment();
  const client = useQueryClient();
  const navigate = useNavigate();
  const [name, setName] = useState(suggestion);
  const create = useMutation({
    ...branchCreateMutation(),
    onSuccess: async ({ name: created }) => {
      await client.invalidateQueries({ queryKey: branchListQueryKey({ path }) });
      onOpenChange(false);
      setName("");
      toast.success(`Switched to the new branch ${created}`);
      if (onCreated) onCreated(created);
      else await navigate({ to: ".", params: { project }, search: (search: object) => ({ ...search, env: created }) });
    },
  });
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <form
          className="grid gap-6"
          onSubmit={(event) => {
            event.preventDefault();
            create.mutate({ path, body: { name: name.trim(), start } });
          }}
        >
          <DialogHeader>
            <DialogTitle>Create a branch</DialogTitle>
            <DialogDescription>
              It starts from <span className="font-mono">{start}</span> and has its own data environment. Nothing you do
              there touches prod.
            </DialogDescription>
          </DialogHeader>
          <Field data-invalid={create.isError}>
            <FieldLabel htmlFor="branch-name">Name</FieldLabel>
            <Input
              id="branch-name"
              autoFocus
              value={name}
              onChange={(event) => setName(event.target.value)}
              className="font-mono"
              placeholder="recency-bins"
            />
            {create.isError ? (
              <FieldError>{errorText(create.error)}</FieldError>
            ) : (
              <FieldDescription>Letters, digits, - _ . and /</FieldDescription>
            )}
          </Field>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
              Cancel
            </Button>
            <Button type="submit" disabled={!name.trim() || create.isPending}>
              Create branch
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
