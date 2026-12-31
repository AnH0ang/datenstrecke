import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";
import { BookOpenIcon, CopyIcon } from "lucide-react";
import { toast } from "sonner";

import { useEnvironment } from "@/entities/environment";
import { errorText, modelCodeGetOptions, modelNotebookCreateMutation, type Version } from "@/shared/api";
import { every, Form, identifier, required, useAppForm } from "@/shared/form";
import { ActionButton } from "@/shared/kit";
import { Button } from "@datenstrecke/ui/components/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@datenstrecke/ui/components/dialog";
import { Skeleton } from "@datenstrecke/ui/components/skeleton";
import { CodeEditor } from "@/widgets/code-editor";

type Props = { node: string; version: Version; open: boolean; onOpenChange: (open: boolean) => void };

/** The code that trains a version again, to read, to copy or to go on with as a notebook of the project. */
export function TrainingCode({ node, version, open, onOpenChange }: Props) {
  const { project, path, query, env, branch, isMain, allowed } = useEnvironment();
  const navigate = useNavigate();
  const fingerprint = version.snapshot.fingerprint;
  const code = useQuery({
    ...modelCodeGetOptions({ path: { project, node }, query: { ...query, fingerprint } }),
    enabled: open,
    retry: false,
  });
  const create = useMutation({
    ...modelNotebookCreateMutation(),
    onSuccess: () => {
      toast.success(t`Added to the notebooks of ${branch}`);
      void navigate({ to: "/projects/$project/notebooks", params: { project }, search: { env } });
    },
  });
  const form = useAppForm({
    defaultValues: { name: `train_${node}` },
    onSubmit: ({ value }) => create.mutate({ path: { ...path, node }, body: { branch, fingerprint, ...value } }),
  });
  const copy = async () => {
    await navigator.clipboard.writeText(code.data?.code ?? "");
    toast.success(t`Copied`);
  };
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="flex h-[85vh] flex-col sm:max-w-4xl">
        <DialogHeader>
          <DialogTitle>
            <Trans>Training code of version {version.version}</Trans>
          </DialogTitle>
          <DialogDescription>
            <Trans>
              A marimo notebook that fits the same model from the current rows. Change it to try something that the form
              does not offer.
            </Trans>
          </DialogDescription>
        </DialogHeader>
        <div className="min-h-0 flex-1 overflow-hidden rounded-md border">
          {code.isError ? (
            <p className="p-4 text-sm text-muted-foreground">{errorText(code.error)}</p>
          ) : code.data ? (
            <CodeEditor path={`train_${node}.py`} value={code.data.code} readOnly className="h-full" />
          ) : (
            <Skeleton className="m-4 h-40" />
          )}
        </div>
        <Form form={form} className="flex flex-wrap items-end justify-end gap-3">
          <form.AppField name="name" validators={{ onSubmit: every(required, identifier) }}>
            {(field) => (
              <field.TextField
                id="training-notebook-name"
                label={t`Name of the notebook`}
                error={create.isError ? errorText(create.error) : undefined}
                className="font-mono"
              />
            )}
          </form.AppField>
          <Button type="button" variant="outline" disabled={!code.data} onClick={() => void copy()}>
            <CopyIcon /> <Trans>Copy</Trans>
          </Button>
          <ActionButton
            type="submit"
            disabled={!code.data || create.isPending}
            blocked={isMain ? t`main is read-only. Switch to a branch to add a notebook` : allowed("code:write")}
          >
            <BookOpenIcon /> <Trans>Add to the notebooks</Trans>
          </ActionButton>
        </Form>
      </DialogContent>
    </Dialog>
  );
}
