import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";
import { TagsIcon } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { useEnvironment } from "@/entities/environment";
import { graphDerive, nodeSet, useFlowDocument } from "@/entities/flow";
import { type Cluster, flowFileListOptions } from "@/shared/api";
import { Form, useAppForm } from "@/shared/form";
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
import { Field, FieldError, FieldLabel } from "@datenstrecke/ui/components/field";
import { Input } from "@datenstrecke/ui/components/input";

import { namesNow, namesOf, namesProblem, usualName } from "../model/clusters";
import { ClusterMark } from "./ClusterMark";

type Props = { node: string; clusters: Cluster[] };

/** Names for the clusters, written into the flow as unsaved changes that can be looked at first. */
export function ClusterNames({ node, clusters }: Props) {
  const { project, env, branch, path, locked } = useEnvironment();
  const navigate = useNavigate();
  /** What the form starts with, while it is open. */
  const [asked, setAsked] = useState<{ writer: string; names: string[] } | null>(null);
  const { data } = useQuery({ ...flowFileListOptions({ path, query: { ref: branch } }), enabled: !locked });
  const ask = () => {
    if (!data) return;
    const wanted = `${project}@${branch}`;
    // Unsaved changes of this branch stay. Those of another one are not here to be kept.
    if (useFlowDocument.getState().key !== wanted) useFlowDocument.getState().open(wanted, data.commit, data.files);
    const { byName } = graphDerive(useFlowDocument.getState().files);
    const writer = byName[byName[node]?.writer?.name ?? ""];
    if (writer?.type === "train_clusters")
      setAsked({ writer: writer.name, names: namesNow(clusters, writer.value.names) });
    else toast.info(t`No train_clusters transform writes ${node} on ${branch}`);
  };
  const save = (writer: string, names: string[]) => {
    useFlowDocument.getState().edit((files) => nodeSet(files, writer, ["names"], namesOf(names)));
    toast.success(t`The names are set in ${writer}`, {
      description: t`Save the flow and retrain the model. The new version has them.`,
    });
    void navigate({ to: "/projects/$project", params: { project }, search: { env, node: writer } });
  };
  return (
    <>
      <ActionButton size="sm" variant="outline" blocked={locked} disabled={!data && !locked} onClick={ask}>
        <TagsIcon /> <Trans>Name them</Trans>
      </ActionButton>
      <Dialog open={asked !== null} onOpenChange={() => setAsked(null)}>
        <DialogContent className="flex max-h-[85vh] flex-col">
          {asked && (
            <NamesForm
              names={asked.names}
              onClose={() => setAsked(null)}
              onSave={(names) => save(asked.writer, names)}
            />
          )}
        </DialogContent>
      </Dialog>
    </>
  );
}

type FormProps = { names: string[]; onClose: () => void; onSave: (names: string[]) => void };

/** It is there only while the dialog is open, so it starts with the present names every time. */
function NamesForm({ names, onClose, onSave }: FormProps) {
  const form = useAppForm({
    defaultValues: { names },
    validators: { onChange: ({ value }) => namesProblem(value.names) },
    onSubmit: ({ value }) => onSave(value.names),
  });
  return (
    <Form form={form} className="contents">
      <DialogHeader>
        <DialogTitle>
          <Trans>Name the clusters</Trans>
        </DialogTitle>
        <DialogDescription>
          <Trans>
            Predictions use these names. They go by size, the largest cluster first, so look at them again when other
            rows or another number of clusters change the order.
          </Trans>
        </DialogDescription>
      </DialogHeader>
      <div className="-mx-1 min-h-0 flex-1 space-y-3 overflow-y-auto p-1">
        {names.map((_, place) => (
          <form.Field key={place} name={`names[${place}]`}>
            {(field) => (
              <Field orientation="horizontal" className="gap-3">
                <FieldLabel htmlFor={`cluster-${place}`} className="flex-none">
                  <ClusterMark place={place} />
                  <span className="sr-only">
                    <Trans>Name of cluster {place + 1}</Trans>
                  </span>
                </FieldLabel>
                <Input
                  id={`cluster-${place}`}
                  value={field.state.value}
                  placeholder={usualName(place)}
                  onChange={(event) => field.handleChange(event.target.value)}
                />
              </Field>
            )}
          </form.Field>
        ))}
      </div>
      <form.Subscribe selector={(state) => [state.errorMap.onChange, state.canSubmit] as const}>
        {([problem, ready]) => (
          <>
            {typeof problem === "string" && <FieldError>{problem}</FieldError>}
            <DialogFooter>
              <Button type="button" variant="outline" onClick={onClose}>
                <Trans>Cancel</Trans>
              </Button>
              <Button type="submit" disabled={!ready}>
                <Trans>Set in the flow</Trans>
              </Button>
            </DialogFooter>
          </>
        )}
      </form.Subscribe>
    </Form>
  );
}
