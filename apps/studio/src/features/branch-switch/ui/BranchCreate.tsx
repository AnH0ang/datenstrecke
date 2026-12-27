import { Button } from "@datenstrecke/ui/components/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@datenstrecke/ui/components/dialog";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";
import { toast } from "sonner";

import { useEnvironment } from "@/entities/environment";
import { branchCreateMutation, branchListQueryKey, errorText } from "@/shared/api";
import { Form, useAppForm } from "@/shared/form";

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
  const create = useMutation({
    ...branchCreateMutation(),
    onSuccess: async ({ name: created }) => {
      await client.invalidateQueries({ queryKey: branchListQueryKey({ path }) });
      onOpenChange(false);
      toast.success(`Switched to the new branch ${created}`);
      if (onCreated) onCreated(created);
      else await navigate({ to: ".", params: { project }, search: (search: object) => ({ ...search, env: created }) });
    },
  });
  const form = useAppForm({
    defaultValues: { name: suggestion },
    onSubmit: ({ value, formApi }) =>
      create.mutate({ path, body: { name: value.name.trim(), start } }, { onSuccess: () => formApi.reset() }),
  });
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <Form form={form} className="grid gap-6">
          <DialogHeader>
            <DialogTitle>Create a branch</DialogTitle>
            <DialogDescription>
              It starts from <span className="font-mono">{start}</span> and has its own data environment. Nothing you do
              there touches prod.
            </DialogDescription>
          </DialogHeader>
          <form.AppField name="name">
            {(field) => (
              <field.TextField
                id="branch-name"
                label="Name"
                description="Letters, digits, - _ . and /"
                error={create.isError ? errorText(create.error) : undefined}
                autoFocus
                className="font-mono"
                placeholder="recency-bins"
              />
            )}
          </form.AppField>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
              Cancel
            </Button>
            <form.Subscribe selector={(state) => !state.values.name.trim()}>
              {(empty) => (
                <Button type="submit" disabled={empty || create.isPending}>
                  Create branch
                </Button>
              )}
            </form.Subscribe>
          </DialogFooter>
        </Form>
      </DialogContent>
    </Dialog>
  );
}
