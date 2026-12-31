import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";
import { PresentationIcon } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { useEnvironment } from "@/entities/environment";
import { itemsSet, reportFile, type ReportItem, reportName, reportRead, reportWrite, WIDTHS } from "@/entities/report";
import type { Width } from "@/entities/report";
import { useFileSave } from "@/features/file-save";
import { errorText, fileGetOptions, reportListOptions, type ReportListOutput } from "@/shared/api";
import { Form, required, useAppForm } from "@/shared/form";
import { ActionButton, Name } from "@/shared/kit";
import { useStored } from "@/shared/lib/storage";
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

type Props = {
  /** What is added: a chart or a table, with what it reads. */
  item: ReportItem;
  /** What it is called when nobody gives it a name. */
  title: string;
  disabled?: boolean;
};

/** Puts what is on the page into a report, as one commit on the branch. */
export function AddToReport({ item, title, disabled = false }: Props) {
  const { path, branch, locked } = useEnvironment();
  const [open, setOpen] = useState(false);
  const { data } = useQuery({ ...reportListOptions({ path, query: { ref: branch } }), enabled: open });
  return (
    <>
      <ActionButton size="sm" variant="outline" blocked={locked} disabled={disabled} onClick={() => setOpen(true)}>
        <PresentationIcon /> <Trans>Add to report</Trans>
      </ActionButton>
      <Dialog open={open && data !== undefined} onOpenChange={setOpen}>
        <DialogContent>
          {data && <AddForm item={item} title={title} reports={data.reports} onClose={() => setOpen(false)} />}
        </DialogContent>
      </Dialog>
    </>
  );
}

const NEW = "(new)";

function AddForm({
  item,
  title,
  reports,
  onClose,
}: Omit<Props, "disabled"> & { reports: ReportListOutput["reports"]; onClose: () => void }) {
  const { project, env, path, branch } = useEnvironment();
  const client = useQueryClient();
  const navigate = useNavigate();
  const save = useFileSave({ quiet: true });
  const [last, setLast] = useStored(`report:${project}`, "");
  const form = useAppForm({
    defaultValues: {
      report: (reports.find((report) => report.name === last) ?? reports[0])?.name ?? NEW,
      called: "",
      title: "",
      width: "half",
    },
    onSubmit: async ({ value }) => {
      const added: ReportItem = { ...item, width: value.width as Width };
      if (value.title.trim()) added.title = value.title.trim();
      const known = reports.find((report) => report.name === value.report);
      const name =
        known?.name ??
        reportName(
          value.called,
          reports.map((report) => report.name),
        );
      const file = known?.file ?? reportFile(name);
      let [content, hash]: [string, string | null] = [
        reportWrite({ title: value.called.trim(), items: [added] }),
        null,
      ];
      if (known) {
        // The newest version, because somebody else may have added something since.
        const before = await client
          .fetchQuery({ ...fileGetOptions({ path: { ...path, path: file }, query: { ref: branch } }), staleTime: 0 })
          .catch((error: unknown) => void toast.error(errorText(error)));
        const report = before && reportRead(before.content);
        if (!before || !report) return;
        content = itemsSet(before.content, [...report.items, added]);
        hash = before.hash;
      }
      const message = `Add ${added.title ?? title} to ${file}`;
      save.mutate(
        { message, files: [{ path: file, content, base_hash: hash }] },
        {
          onSuccess: () => {
            setLast(name);
            onClose();
            toast.success(t`Added to ${known?.title ?? value.called.trim()}`, {
              action: {
                label: t`Open`,
                onClick: () =>
                  void navigate({
                    to: "/projects/$project/reports/$report",
                    params: { project, report: name },
                    search: { env },
                  }),
              },
            });
          },
        },
      );
    },
  });
  return (
    <Form form={form} className="grid gap-6">
      <DialogHeader>
        <DialogTitle>
          <Trans>Add to a report</Trans>
        </DialogTitle>
        <DialogDescription>
          <Trans>
            One commit on <Name>{branch}</Name>. prod shows it once the branch is published.
          </Trans>
        </DialogDescription>
      </DialogHeader>
      <FieldGroup className="gap-4">
        <form.AppField name="report">
          {(field) => (
            <field.SelectField
              id="report"
              label={t`Report`}
              options={[
                ...reports.map((report) => ({ value: report.name, label: report.title })),
                { value: NEW, label: t`New report` },
              ]}
            />
          )}
        </form.AppField>
        <form.Subscribe selector={(state) => state.values.report === NEW}>
          {(isNew) =>
            isNew && (
              <form.AppField name="called" validators={{ onSubmit: ({ value }) => required({ value: value.trim() }) }}>
                {(field) => (
                  <field.TextField
                    id="report-title"
                    label={t`Title of the report`}
                    placeholder={t`Sales at a glance`}
                    autoFocus
                  />
                )}
              </form.AppField>
            )
          }
        </form.Subscribe>
        <form.AppField name="title">
          {(field) => (
            <field.TextField
              id="item-title"
              label={item.type === "table" ? t`Title of the table` : t`Title of the chart`}
              placeholder={title}
            />
          )}
        </form.AppField>
        <form.AppField name="width">
          {(field) => (
            <field.SelectField
              id="item-width"
              label={t`Width`}
              options={Object.entries(WIDTHS).map(([value, label]) => ({ value, label }))}
            />
          )}
        </form.AppField>
      </FieldGroup>
      <DialogFooter>
        <Button type="button" variant="outline" onClick={onClose}>
          <Trans>Cancel</Trans>
        </Button>
        <Button type="submit" disabled={save.isPending}>
          <Trans>Add</Trans>
        </Button>
      </DialogFooter>
    </Form>
  );
}
