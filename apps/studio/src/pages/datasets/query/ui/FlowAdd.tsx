import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";
import { WorkflowIcon } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { useEnvironment } from "@/entities/environment";
import { type Files, flowName, graphDerive, nameFree, transformAdd, useFlowDocument } from "@/entities/flow";
import { flowFileListOptions } from "@/shared/api";
import { every, Form, identifier, required, useAppForm } from "@/shared/form";
import { ActionButton } from "@/shared/kit";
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

type Props = { query: string; sources: { name: string }[] };

/** The datasets whose name stands in a query, as the engine finds them, in the order of the query. */
const readBy = (query: string, sources: Props["sources"]) => {
  const names = new Set(sources.map((source) => source.name));
  return [...new Set(query.match(/\w+/g))].filter((word) => names.has(word));
};

/** Puts a query into the flow as an `sql` transform, as an unsaved change that can be looked at first. */
export function FlowAdd({ query, sources }: Props) {
  const { project, branch, path, locked } = useEnvironment();
  const [open, setOpen] = useState(false);
  const { data } = useQuery({ ...flowFileListOptions({ path, query: { ref: branch } }), enabled: open });
  const wanted = `${project}@${branch}`;
  const inputs = readBy(query, sources);
  const start = () => {
    if (inputs.length) setOpen(true);
    else toast.info(t`The query names no dataset, so it has nothing to read in a flow`);
  };
  const add = (edit: (files: Files) => Files) => {
    if (!data) return;
    // Unsaved changes of this branch stay. Those of another one are not here to be kept.
    if (useFlowDocument.getState().key !== wanted) useFlowDocument.getState().open(wanted, data.commit, data.files);
    useFlowDocument.getState().edit(edit);
  };
  const files = () => {
    const document = useFlowDocument.getState();
    if (document.key === wanted) return document.files;
    return Object.fromEntries((data?.files ?? []).map((file) => [file.path, file.content]));
  };
  return (
    <>
      <ActionButton variant="outline" blocked={locked} disabled={!query.trim()} onClick={start}>
        <WorkflowIcon /> <Trans>Add to the flow</Trans>
      </ActionButton>
      <Dialog open={open && data !== undefined} onOpenChange={setOpen}>
        <DialogContent>
          {data && <AddForm query={query} inputs={inputs} files={files()} onAdd={add} onClose={() => setOpen(false)} />}
        </DialogContent>
      </Dialog>
    </>
  );
}

type FormProps = {
  query: string;
  inputs: string[];
  files: Files;
  onAdd: (edit: (files: Files) => Files) => void;
  onClose: () => void;
};

function AddForm({ query, inputs, files, onAdd, onClose }: FormProps) {
  const { project, env } = useEnvironment();
  const navigate = useNavigate();
  const graph = graphDerive(files);
  const taken = graph.nodes.map((node) => node.name);
  const flows = graph.flows.map((flow) => flow.file);
  const form = useAppForm({
    defaultValues: {
      dataset: nameFree("result", taken),
      flow: graph.byName[inputs[0] ?? ""]?.file ?? flows[0] ?? "flows/main.yaml",
    },
    onSubmit: ({ value }) => {
      const name = nameFree(`query_${value.dataset}`, taken);
      const transform = {
        type: "sql",
        inputs: Object.fromEntries(inputs.map((input) => [input, input])),
        outputs: { data: value.dataset },
        query: `${query.trim()}\n`,
      };
      onAdd((before) => transformAdd(before, value.flow, name, transform));
      onClose();
      toast.success(t`${value.dataset} is in the flow`, { description: t`Save the flow to keep it.` });
      void navigate({ to: "/projects/$project", params: { project }, search: { env, flow: value.flow, node: name } });
    },
  });
  const free = ({ value }: { value: string }) => (taken.includes(value) ? t`${value} is already used` : undefined);
  return (
    <Form form={form} className="grid gap-6">
      <DialogHeader>
        <DialogTitle>
          <Trans>Add to the flow</Trans>
        </DialogTitle>
        <DialogDescription>
          <Trans>
            An sql transform with this query, and the dataset that it writes. It is built again whenever its inputs
            change.
          </Trans>
        </DialogDescription>
      </DialogHeader>
      <FieldGroup className="gap-4">
        <form.AppField name="dataset" validators={{ onChange: every(required, identifier, free) }}>
          {(field) => (
            <field.TextField
              id="flow-dataset"
              label={t`Name of the dataset`}
              autoFocus
              className="font-mono"
              onFocus={(event) => event.target.select()}
            />
          )}
        </form.AppField>
        <form.AppField name="flow">
          {(field) => (
            <field.SelectField
              id="flow-file"
              label={t`Flow`}
              options={flows.map((file) => ({ value: file, label: flowName(file) }))}
            />
          )}
        </form.AppField>
      </FieldGroup>
      <DialogFooter>
        <Button type="button" variant="outline" onClick={onClose}>
          <Trans>Cancel</Trans>
        </Button>
        <form.Subscribe selector={(state) => state.canSubmit}>
          {(ready) => (
            <Button type="submit" disabled={!ready}>
              <Trans>Add</Trans>
            </Button>
          )}
        </form.Subscribe>
      </DialogFooter>
    </Form>
  );
}
