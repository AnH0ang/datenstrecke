import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useNavigate } from "@tanstack/react-router";

import { useEnvironment } from "@/entities/environment";
import { reportFile, reportName, reportWrite } from "@/entities/report";
import { useFileSave } from "@/features/file-save";
import { Form, required, useAppForm } from "@/shared/form";
import { Name } from "@/shared/kit";
import { Button } from "@datenstrecke/ui/components/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@datenstrecke/ui/components/dialog";
import { FieldGroup } from "@datenstrecke/ui/components/field";

type Props = { open: boolean; onOpenChange: (open: boolean) => void; taken: { name: string }[] };

/** An empty report, which opens for editing. */
export function NewReport({ open, onOpenChange, taken }: Props) {
  const { project, env, branch } = useEnvironment();
  const navigate = useNavigate();
  const save = useFileSave();
  const form = useAppForm({
    defaultValues: { title: "", description: "" },
    onSubmit: ({ value, formApi }) => {
      const title = value.title.trim();
      const name = reportName(
        title,
        taken.map((report) => report.name),
      );
      const content = reportWrite({ title, description: value.description.trim(), items: [] });
      save.mutate(
        { message: `Add the report ${title}`, files: [{ path: reportFile(name), content, base_hash: null }] },
        {
          onSuccess: () => {
            onOpenChange(false);
            formApi.reset();
            void navigate({
              to: "/projects/$project/reports/$report",
              params: { project, report: name },
              search: { env, edit: true },
            });
          },
        },
      );
    },
  });
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <Form form={form} className="grid gap-6">
          <DialogHeader>
            <DialogTitle>
              <Trans>New report</Trans>
            </DialogTitle>
            <DialogDescription>
              <Trans>
                One commit on <Name>{branch}</Name>. prod shows it once the branch is published.
              </Trans>
            </DialogDescription>
          </DialogHeader>
          <FieldGroup className="gap-4">
            <form.AppField name="title" validators={{ onSubmit: ({ value }) => required({ value: value.trim() }) }}>
              {(field) => <field.TextField id="title" label={t`Title`} placeholder={t`Sales at a glance`} autoFocus />}
            </form.AppField>
            <form.AppField name="description">
              {(field) => (
                <field.TextField
                  id="description"
                  label={t`Description`}
                  placeholder={t`What it answers, and for whom`}
                />
              )}
            </form.AppField>
          </FieldGroup>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
              <Trans>Cancel</Trans>
            </Button>
            <Button type="submit" disabled={save.isPending}>
              <Trans>Create</Trans>
            </Button>
          </DialogFooter>
        </Form>
      </DialogContent>
    </Dialog>
  );
}
