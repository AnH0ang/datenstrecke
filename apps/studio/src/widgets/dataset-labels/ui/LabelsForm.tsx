import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useQuery, useQueryClient } from "@tanstack/react-query";

import { labelsKnown, tagsRead, TRUST } from "@/entities/dataset";
import { useEnvironment } from "@/entities/environment";
import { nodeSet } from "@/entities/flow";
import { useFileSave } from "@/features/file-save";
import { flowFileListOptions, nodeListOptions } from "@/shared/api";
import { duration, Form, useAppForm } from "@/shared/form";
import { Combobox } from "@/shared/kit";
import { Button } from "@datenstrecke/ui/components/button";
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@datenstrecke/ui/components/field";

import type { Labels } from "./LabelsCard";

/** Stands in the list for a dataset without a label, because a value there cannot be empty. */
const NONE = "none";

/** What is empty is left out of the flow file. */
const FIELDS = ["owner", "tags", "trust", "instead", "max_age"] as const;

/** Writes the labels into the flow file of the dataset, as a commit on the branch. */
export function LabelsForm({ state, onClose }: { state: Labels; onClose: () => void }) {
  const { project, path, query, branch } = useEnvironment();
  const client = useQueryClient();
  const flows = useQuery(flowFileListOptions({ path, query: { ref: branch } }));
  const { data: nodes } = useQuery(nodeListOptions({ path, query }));
  const datasets = (nodes?.nodes ?? []).filter((node) => node.role === "dataset");
  const save = useFileSave();
  const form = useAppForm({
    defaultValues: {
      owner: state.owner,
      tags: state.tags.join(", "),
      trust: state.trust || NONE,
      instead: state.instead,
      max_age: state.max_age,
    },
    onSubmit: ({ value }) => {
      if (!flows.data) return;
      const files = Object.fromEntries(flows.data.files.map((file) => [file.path, file.content]));
      const tags = tagsRead(value.tags);
      const values = {
        owner: value.owner.trim() || undefined,
        tags: tags.length ? tags : undefined,
        trust: value.trust === NONE ? undefined : value.trust,
        instead: (value.trust === "deprecated" && value.instead) || undefined,
        max_age: value.max_age.trim() || undefined,
      };
      const next = FIELDS.reduce((result, name) => nodeSet(result, state.node, [name], values[name]), files);
      const changed = flows.data.files.filter((file) => next[file.path] !== file.content);
      if (!changed.length) return onClose();
      save.mutate(
        {
          message: `Label ${state.node}`,
          files: changed.map((file) => ({ path: file.path, content: next[file.path] ?? null, base_hash: file.hash })),
        },
        {
          onSuccess: async () => {
            await Promise.all([
              ...["nodeGet", "nodeList", "graphGet"].map((id) => client.invalidateQueries({ queryKey: [{ _id: id }] })),
              client.invalidateQueries({ queryKey: ["check", project] }),
            ]);
            onClose();
          },
        },
      );
    },
  });
  return (
    <Form form={form}>
      <FieldGroup className="gap-4">
        <form.Field name="owner">
          {(field) => (
            <Field>
              <FieldLabel htmlFor="label-owner">
                <Trans>Owner</Trans>
              </FieldLabel>
              <Combobox
                free
                mono={false}
                id="label-owner"
                value={field.state.value}
                onChange={field.handleChange}
                options={labelsKnown(datasets).owners.map((owner) => ({ value: owner }))}
                placeholder={t`A person, a team or an address`}
              />
            </Field>
          )}
        </form.Field>
        <form.AppField name="tags">
          {(field) => (
            <field.TextField
              id="label-tags"
              label={t`Tags`}
              description={t`Separated by commas`}
              placeholder={t`finance, daily`}
            />
          )}
        </form.AppField>
        <form.AppField name="trust">
          {(field) => (
            <field.SelectField
              id="label-trust"
              label={t`Label`}
              options={Object.entries(TRUST).map(([value, label]) => ({ value: value || NONE, label }))}
            />
          )}
        </form.AppField>
        <form.Subscribe selector={({ values }) => values.trust}>
          {(trust) =>
            trust === "deprecated" && (
              <form.Field name="instead">
                {(field) => (
                  <Field>
                    <FieldLabel htmlFor="label-instead">
                      <Trans>Use instead</Trans>
                    </FieldLabel>
                    <Combobox
                      id="label-instead"
                      value={field.state.value}
                      onChange={(next) => field.handleChange(next === field.state.value ? "" : next)}
                      options={datasets
                        .filter((node) => node.node !== state.node)
                        .map((node) => ({ value: node.node, hint: node.kind }))}
                      placeholder={t`Choose a dataset`}
                    />
                    <FieldDescription>
                      <Trans>What reads this one is told to use it</Trans>
                    </FieldDescription>
                  </Field>
                )}
              </form.Field>
            )
          }
        </form.Subscribe>
        <form.AppField name="max_age" validators={{ onSubmit: ({ value }) => duration({ value: value.trim() }) }}>
          {(field) => (
            <field.TextField
              id="label-max-age"
              label={t`Highest age`}
              description={t`How old its snapshot in prod may get. A notification can tell when it is older`}
              placeholder="26h"
            />
          )}
        </form.AppField>
        <div className="flex justify-end gap-2">
          <Button type="button" size="sm" variant="outline" onClick={onClose}>
            <Trans>Cancel</Trans>
          </Button>
          <Button type="submit" size="sm" disabled={save.isPending || !flows.data}>
            <Trans>Save</Trans>
          </Button>
        </div>
      </FieldGroup>
    </Form>
  );
}
