import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { TriangleAlertIcon } from "lucide-react";
import { toast } from "sonner";

import { useEnvironment } from "@/entities/environment";
import { changedFiles, useFlowDocument } from "@/entities/flow";
import {
  branchListQueryKey,
  commitCreateMutation,
  errorCode,
  errorDetails,
  errorText,
  fileMerge,
  flowFileListQueryKey,
} from "@/shared/api";
import { Form, useAppForm } from "@/shared/form";
import { Name } from "@/shared/kit";
import { Alert, AlertDescription, AlertTitle } from "@/shared/ui/alert";
import { Badge } from "@/shared/ui/badge";
import { Button } from "@/shared/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/shared/ui/dialog";

/** Commits the edited files with a message. A newer commit on the branch offers a merge. */
export function SaveDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) {
  const { path, branch } = useEnvironment();
  const client = useQueryClient();
  const { base, files, saved, edit } = useFlowDocument();
  const changes = changedFiles(base, files);
  const save = useMutation({
    ...commitCreateMutation(),
    onSuccess: async (done) => {
      saved(done.commit, done.files);
      onOpenChange(false);
      toast.success(t`Saved to ${branch}`);
      await Promise.all([
        client.invalidateQueries({ queryKey: flowFileListQueryKey({ path, query: { ref: branch } }) }),
        client.invalidateQueries({ queryKey: branchListQueryKey({ path }) }),
      ]);
    },
  });
  const form = useAppForm({
    defaultValues: { message: "" },
    onSubmit: ({ value, formApi }) =>
      save.mutate(
        {
          path,
          body: {
            branch,
            message: value.message.trim() || `Edit ${changes.map((file) => file.path.split("/").at(-1)).join(", ")}`,
            files: changes,
          },
        },
        { onSuccess: () => formApi.reset() },
      ),
  });
  const stale = errorCode(save.error) === "stale_file";
  const merge = useMutation({
    mutationFn: async () => {
      const merged: { path: string; content: string; hash: string }[] = [];
      let conflict = false;
      for (const file of changes) {
        if (file.content === null || file.base_hash === null) continue;
        const { data } = await fileMerge({
          path,
          body: { branch, path: file.path, base_hash: file.base_hash, content: file.content },
          throwOnError: true,
        });
        merged.push({ path: file.path, content: data.content, hash: data.base_hash });
        conflict ||= data.conflict;
      }
      return { merged, conflict };
    },
    onSuccess: ({ merged, conflict }) => {
      const state = useFlowDocument.getState();
      useFlowDocument.setState({
        base: {
          ...state.base,
          ...Object.fromEntries(
            merged.map((file) => [file.path, { hash: file.hash, content: state.base[file.path]?.content ?? "" }]),
          ),
        },
      });
      edit((before) => ({ ...before, ...Object.fromEntries(merged.map((file) => [file.path, file.content])) }));
      save.reset();
      if (conflict) {
        onOpenChange(false);
        toast.warning(t`Both sides changed the same lines. Resolve the marked places in the YAML view, then save`);
      } else toast.success(t`Merged with the newer version. Save to keep it`);
    },
    onError: (error) => toast.error(errorText(error)),
  });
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
                    onClick={() => merge.mutate()}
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
