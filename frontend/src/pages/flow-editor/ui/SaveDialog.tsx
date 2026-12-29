import { useMutation, useQueryClient } from "@tanstack/react-query";
import { TriangleAlertIcon } from "lucide-react";
import { toast } from "sonner";

import { useEnvironment } from "@/entities/environment";
import { changedFiles, useFlowDocument } from "@/entities/flow";
import { flowMerge, flowSave } from "@/features/file-save";
import { errorCode, errorDetails, errorText } from "@/shared/api";
import { Form, useAppForm } from "@/shared/form";
import { Name } from "@/shared/kit";
import { Alert, AlertDescription, AlertTitle } from "@/shared/ui/alert";
import { Badge } from "@/shared/ui/badge";
import { Button } from "@/shared/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/shared/ui/dialog";

/** Commits the edited files with a message. A newer commit on the branch offers a merge. */
export function SaveDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) {
  const { project, branch } = useEnvironment();
  const client = useQueryClient();
  const { base, files } = useFlowDocument();
  const changes = changedFiles(base, files);
  const save = useMutation({
    mutationFn: (message: string) => flowSave({ client, project, branch }, message),
    onSuccess: () => {
      onOpenChange(false);
      toast.success(`Saved to ${branch}`);
    },
  });
  const form = useAppForm({
    defaultValues: { message: "" },
    onSubmit: ({ value, formApi }) =>
      save.mutate(value.message.trim() || `Edit ${changes.map((file) => file.path.split("/").at(-1)).join(", ")}`, {
        onSuccess: () => formApi.reset(),
      }),
  });
  const stale = errorCode(save.error) === "stale_file";
  const merge = useMutation({
    mutationFn: () => flowMerge({ client, project, branch }),
    onSuccess: (conflict) => {
      save.reset();
      if (conflict) {
        onOpenChange(false);
        toast.warning("Both sides changed the same lines. Resolve the marked places in the YAML view, then save");
      } else toast.success("Merged with the newer version. Save to keep it");
    },
    onError: (error) => toast.error(errorText(error)),
  });
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <Form form={form} className="grid gap-6">
          <DialogHeader>
            <DialogTitle>
              Save to <Name>{branch}</Name>
            </DialogTitle>
            <DialogDescription>One commit with these files. prod does not change before you publish.</DialogDescription>
          </DialogHeader>
          <ul className="space-y-1.5 text-sm">
            {changes.map((file) => (
              <li key={file.path} className="flex items-center justify-between">
                <span className="font-mono text-[0.8125rem]">{file.path}</span>
                <Badge variant="outline" className="font-normal">
                  {file.content === null ? "Deleted" : file.base_hash === null ? "New" : "Changed"}
                </Badge>
              </li>
            ))}
          </ul>
          <form.AppField name="message">
            {(field) => <field.TextField id="message" label="Message" autoFocus placeholder="What changes, and why" />}
          </form.AppField>
          {save.isError && (
            <Alert variant={stale ? "default" : "destructive"}>
              <TriangleAlertIcon />
              <AlertTitle>{stale ? "Somebody saved a newer version" : "This cannot be saved yet"}</AlertTitle>
              <AlertDescription>
                <p>{errorText(save.error)}</p>
                {!stale && errorDetails(save.error).map((text) => <p key={text}>{text}</p>)}
                {stale && (
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    className="mt-2"
                    onClick={() => merge.mutate()}
                    disabled={merge.isPending}
                  >
                    Merge it into my edit
                  </Button>
                )}
              </AlertDescription>
            </Alert>
          )}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
              Cancel
            </Button>
            <Button type="submit" disabled={!changes.length || save.isPending}>
              Save
            </Button>
          </DialogFooter>
        </Form>
      </DialogContent>
    </Dialog>
  );
}
