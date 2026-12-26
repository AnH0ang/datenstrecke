import { useMutation, useQueryClient } from "@tanstack/react-query";
import { TriangleAlertIcon } from "lucide-react";
import { useState } from "react";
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
import { Alert, AlertDescription, AlertTitle } from "@/shared/ui/alert";
import { Badge } from "@/shared/ui/badge";
import { Button } from "@/shared/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/shared/ui/dialog";
import { Field, FieldLabel } from "@/shared/ui/field";
import { Input } from "@/shared/ui/input";

/** Commits the edited files with a message. A newer commit on the branch offers a merge. */
export function SaveDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) {
  const { path, branch } = useEnvironment();
  const client = useQueryClient();
  const { base, files, saved, edit } = useFlowDocument();
  const [message, setMessage] = useState("");
  const changes = changedFiles(base, files);
  const save = useMutation({
    ...commitCreateMutation(),
    onSuccess: async (done) => {
      saved(done.commit, done.files);
      setMessage("");
      onOpenChange(false);
      toast.success(`Saved to ${branch}`);
      await Promise.all([
        client.invalidateQueries({ queryKey: flowFileListQueryKey({ path, query: { ref: branch } }) }),
        client.invalidateQueries({ queryKey: branchListQueryKey({ path }) }),
      ]);
    },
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
        toast.warning("Both sides changed the same lines. Resolve the marked places in the YAML view, then save");
      } else toast.success("Merged with the newer version. Save to keep it");
    },
    onError: (error) => toast.error(errorText(error)),
  });
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <form
          className="grid gap-6"
          onSubmit={(event) => {
            event.preventDefault();
            save.mutate({
              path,
              body: {
                branch,
                message: message.trim() || `Edit ${changes.map((file) => file.path.split("/").at(-1)).join(", ")}`,
                files: changes,
              },
            });
          }}
        >
          <DialogHeader>
            <DialogTitle>
              Save to <span className="font-mono">{branch}</span>
            </DialogTitle>
            <DialogDescription>One commit with these files. prod does not change before you publish.</DialogDescription>
          </DialogHeader>
          <ul className="space-y-1.5 text-sm">
            {changes.map((file) => (
              <li key={file.path} className="flex items-center justify-between">
                <span className="font-mono text-[13px]">{file.path}</span>
                <Badge variant="outline" className="font-normal">
                  {file.content === null ? "deleted" : file.base_hash === null ? "new" : "changed"}
                </Badge>
              </li>
            ))}
          </ul>
          <Field>
            <FieldLabel htmlFor="message">Message</FieldLabel>
            <Input
              id="message"
              autoFocus
              value={message}
              onChange={(event) => setMessage(event.target.value)}
              placeholder="What changes, and why"
            />
          </Field>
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
        </form>
      </DialogContent>
    </Dialog>
  );
}
