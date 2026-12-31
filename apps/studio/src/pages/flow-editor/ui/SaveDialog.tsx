import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { TriangleAlertIcon } from "lucide-react";
import { toast } from "sonner";

import { useEnvironment } from "@/entities/environment";
import { changedFiles, useFlowDocument } from "@/entities/flow";
import { flowSave } from "@/features/file-save";
import { errorCode, errorDetails, errorText } from "@/shared/api";
import { Form, useAppForm } from "@/shared/form";
import { Name } from "@/shared/kit";
import { Alert, AlertDescription, AlertTitle } from "@datenstrecke/ui/components/alert";
import { Badge } from "@datenstrecke/ui/components/badge";
import { Button } from "@datenstrecke/ui/components/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@datenstrecke/ui/components/dialog";

import { useTakeOver } from "../model/take-over";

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
      toast.success(t`Saved to ${branch}`);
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
  const merge = useTakeOver();
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <Form form={form} className="grid gap-6">
          <DialogHeader>
            <DialogTitle>
              <Trans>
                Save to <Name>{branch}</Name>
              </Trans>
            </DialogTitle>
            <DialogDescription>
              <Trans>One commit with these files. prod does not change before you publish.</Trans>
            </DialogDescription>
          </DialogHeader>
          <ul className="space-y-1.5 text-sm">
            {changes.map((file) => (
              <li key={file.path} className="flex items-center justify-between">
                <span className="font-mono text-[0.8125rem]">{file.path}</span>
                <Badge variant="outline" className="font-normal">
                  {file.content === null ? t`Deleted` : file.base_hash === null ? t`New` : t`Changed`}
                </Badge>
              </li>
            ))}
          </ul>
          <form.AppField name="message">
            {(field) => (
              <field.TextField id="message" label={t`Message`} autoFocus placeholder={t`What changes, and why`} />
            )}
          </form.AppField>
          {save.isError && (
            <Alert variant={stale ? "default" : "destructive"}>
              <TriangleAlertIcon />
              <AlertTitle>{stale ? t`Somebody saved a newer version` : t`This cannot be saved yet`}</AlertTitle>
              <AlertDescription>
                <p>{errorText(save.error)}</p>
                {!stale && errorDetails(save.error).map((text) => <p key={text}>{text}</p>)}
                {stale && (
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    className="mt-2"
                    onClick={() =>
                      merge.mutate(undefined, {
                        onSuccess: ({ conflict }) => {
                          save.reset();
                          if (conflict) onOpenChange(false);
                        },
                      })
                    }
                    disabled={merge.isPending}
                  >
                    <Trans>Merge it into my edit</Trans>
                  </Button>
                )}
              </AlertDescription>
            </Alert>
          )}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
              <Trans>Cancel</Trans>
            </Button>
            <Button type="submit" disabled={!changes.length || save.isPending}>
              <Trans>Save</Trans>
            </Button>
          </DialogFooter>
        </Form>
      </DialogContent>
    </Dialog>
  );
}
