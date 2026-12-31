import { plural, t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useState } from "react";

import { type Table } from "@/entities/flow";
import { every, Form, identifier, required, useAppForm } from "@/shared/form";
import { Button } from "@datenstrecke/ui/components/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@datenstrecke/ui/components/dialog";
import { Field, FieldLabel } from "@datenstrecke/ui/components/field";
import { TableEditor } from "@/widgets/node-form";

/** A table that is being typed in: a new one, or the one of a dataset. */
export type Typing = { node?: string; table: Table };

const EMPTY: Table = {
  columns: [
    { name: "column_1", type: "String" },
    { name: "column_2", type: "String" },
  ],
  rows: Array.from({ length: 5 }, () => ["", ""]),
};
export const typingNew = (table: Table = EMPTY): Typing => ({ table });

type Props = {
  typing: Typing | null;
  /** The names that are used in the project. */
  taken: string[];
  onClose: () => void;
  onSubmit: (name: string, table: Table) => void;
};

/** Types a small table into the flow, or changes one with more room than the inspector has. */
export const TableDialog = ({ typing, ...props }: Props) => (
  <Dialog open={typing !== null} onOpenChange={(open) => !open && props.onClose()}>
    <DialogContent className="flex max-h-[85vh] flex-col sm:max-w-3xl">
      {typing && <TableForm typing={typing} {...props} />}
    </DialogContent>
  </Dialog>
);

function TableForm({ typing, taken, onClose, onSubmit }: Props & { typing: Typing }) {
  const [table, setTable] = useState(typing.table);
  // Rows that nobody filled in are no rows.
  const rows = table.rows.filter((row) => row.some(Boolean));
  const form = useAppForm({
    defaultValues: { name: typing.node ?? "" },
    onSubmit: ({ value }) => {
      onSubmit(value.name, { ...table, rows });
      onClose();
    },
  });
  const free = ({ value }: { value: string }) => (taken.includes(value) ? t`${value} is already used` : undefined);
  return (
    <Form form={form} className="flex min-h-0 flex-col gap-4">
      <DialogHeader>
        <DialogTitle>{typing.node ? t`The rows of ${typing.node}` : t`A small table`}</DialogTitle>
        <DialogDescription>
          <Trans>
            Type, or paste cells from a spreadsheet into the first one. The rows are kept in the flow file, so every
            change has a history. For more than 1,000 rows, upload a file.
          </Trans>
        </DialogDescription>
      </DialogHeader>
      {!typing.node && (
        <form.AppField name="name" validators={{ onChange: every(required, identifier, free) }}>
          {(field) => (
            <field.TextField id="table-name" label={t`Name`} placeholder="districts" autoFocus className="font-mono" />
          )}
        </form.AppField>
      )}
      <Field className="min-h-0 flex-1" aria-label={t`Rows`}>
        <FieldLabel>
          <Trans>Rows</Trans>
        </FieldLabel>
        <TableEditor table={table} onChange={setTable} />
      </Field>
      <DialogFooter className="items-center">
        <span className="mr-auto text-sm text-muted-foreground">
          {plural(rows.length, { one: "# row", other: "# rows" })},{" "}
          {plural(table.columns.length, { one: "# column", other: "# columns" })}
        </span>
        <Button type="button" variant="outline" onClick={onClose}>
          <Trans>Cancel</Trans>
        </Button>
        <form.Subscribe selector={({ values, canSubmit }) => canSubmit && values.name !== ""}>
          {(ready) => (
            <Button type="submit" disabled={!ready || !rows.length}>
              {typing.node ? t`Apply` : t`Add the table`}
            </Button>
          )}
        </form.Subscribe>
      </DialogFooter>
    </Form>
  );
}
