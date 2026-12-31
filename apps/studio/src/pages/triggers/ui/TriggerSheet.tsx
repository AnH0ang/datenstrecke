import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";

import { graphDerive, manifestSet, paramsOf, useFlowDocument } from "@/entities/flow";
import { useManifest } from "@/features/file-save";
import { every, Form, identifier, required, useAppForm } from "@/shared/form";
import { Combobox } from "@/shared/kit";
import { Button } from "@datenstrecke/ui/components/button";
import { Field, FieldGroup, FieldLabel } from "@datenstrecke/ui/components/field";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetFooter,
  SheetHeader,
  SheetTitle,
} from "@datenstrecke/ui/components/sheet";

import { type Draft, FRESH, isReady, writtenOf } from "../model/draft";
import { CronField } from "./CronField";
import { DatasetsField, type Target } from "./DatasetsField";
import { ParamFields } from "./ParamFields";
import { StartField } from "./StartField";
import { WatchFields } from "./WatchFields";

// Only some browsers list UTC themselves.
const ZONES = [...new Set(["UTC", ...Intl.supportedValuesOf("timeZone")])].map((name) => ({ value: name }));

type Props = {
  draft: Draft | null;
  /** The datasets of the branch. Empty while they are not known. */
  targets: Target[];
  onClose: () => void;
};

export const TriggerSheet = ({ draft, ...props }: Props) => (
  <Sheet open={draft !== null} onOpenChange={(open) => !open && props.onClose()}>
    <SheetContent className="sm:max-w-120">
      <TriggerForm draft={draft ?? FRESH} {...props} />
    </SheetContent>
  </Sheet>
);

/** It is there only while the sheet is open, so it starts with the draft every time. */
function TriggerForm({ draft, targets, onClose }: Props & { draft: Draft }) {
  const manifest = useManifest();
  const files = useFlowDocument((state) => state.files);
  const fresh = draft.name === "";
  const triggers = Object.keys(manifest.value.triggers ?? {});
  const params = paramsOf(manifest.value);
  // Looked up with every render, because the manifest can arrive after the name was typed.
  const taken = (name: string) => (fresh && triggers.includes(name) ? t`${name} exists already` : undefined);
  const form = useAppForm({
    defaultValues: draft,
    onSubmit: ({ value }) =>
      manifest.change(
        `${fresh ? "Add" : "Change"} the trigger ${value.name}`,
        (all) => manifestSet(all, ["triggers", value.name], writtenOf(value, params)),
        onClose,
      ),
  });
  // A trigger names datasets. The transforms that write them run as far as they are stale.
  const known: Target[] = targets.length
    ? targets
    : graphDerive(files)
        .nodes.filter((node) => node.role === "dataset")
        .map((node) => ({ name: node.name, kind: node.kind, read: node.external && !node.writer }));
  return (
    <Form form={form} className="flex h-full min-h-0 flex-col">
      <SheetHeader>
        <SheetTitle>{fresh ? t`New trigger` : t`Edit ${draft.name}`}</SheetTitle>
        <SheetDescription>
          <Trans>A trigger is part of the manifest. It starts builds in prod once the branch is published.</Trans>
        </SheetDescription>
      </SheetHeader>
      <FieldGroup className="min-h-0 flex-1 overflow-auto p-5">
        <form.AppField name="name" validators={{ onSubmit: every(required, identifier) }}>
          {(field) => (
            <field.TextField
              id="trigger-name"
              label={t`Name`}
              error={taken(field.state.value)}
              disabled={!fresh}
              className="font-mono"
              placeholder="weekly_scores"
            />
          )}
        </form.AppField>
        <form.Field name="start">
          {(field) => (
            <>
              <StartField value={field.state.value} onChange={field.handleChange} />
              {field.state.value === "cron" && (
                <form.Field name="cron">
                  {(cron) => <CronField value={cron.state.value} onChange={cron.handleChange} />}
                </form.Field>
              )}
              {field.state.value === "watch" && <WatchFields form={form} targets={known} />}
              {field.state.value === "after" && (
                <form.Field name="after">
                  {(after) => (
                    <Field>
                      <FieldLabel>
                        <Trans>After</Trans>
                      </FieldLabel>
                      <Combobox
                        label={t`After`}
                        value={after.state.value}
                        onChange={after.handleChange}
                        options={triggers.filter((name) => name !== draft.name).map((name) => ({ value: name }))}
                        placeholder={t`Choose a trigger`}
                      />
                    </Field>
                  )}
                </form.Field>
              )}
            </>
          )}
        </form.Field>
        <form.Field name="timezone">
          {(field) => (
            <Field>
              <FieldLabel>
                <Trans>Time zone</Trans>
              </FieldLabel>
              <Combobox
                mono={false}
                label={t`Time zone`}
                value={field.state.value}
                onChange={field.handleChange}
                options={ZONES}
              />
            </Field>
          )}
        </form.Field>
        <form.Field name="build">
          {(field) => (
            <DatasetsField
              label={t`Datasets to build`}
              description={t`Every dataset they come from is brought up to date as well. A model is retrained only when it is named here.`}
              targets={known}
              value={field.state.value}
              onChange={field.handleChange}
            />
          )}
        </form.Field>
        {Object.keys(params).length > 0 && <ParamFields form={form} known={params} />}
      </FieldGroup>
      <SheetFooter className="flex-row justify-end">
        <Button type="button" variant="outline" onClick={onClose}>
          <Trans>Cancel</Trans>
        </Button>
        <form.Subscribe selector={({ values }) => isReady(values, params) && !taken(values.name)}>
          {(ready) => (
            <Button type="submit" disabled={!ready || manifest.saving}>
              <Trans>Save to the branch</Trans>
            </Button>
          )}
        </form.Subscribe>
      </SheetFooter>
    </Form>
  );
}
