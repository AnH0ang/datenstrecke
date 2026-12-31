import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useEffect } from "react";

import { useEnvironment } from "@/entities/environment";
import { manifestSet } from "@/entities/flow";
import { useManifest } from "@/features/file-save";
import { useAppForm, useStore } from "@/shared/form";
import { Name } from "@/shared/kit";
import { Field, FieldContent, FieldDescription, FieldGroup, FieldLabel } from "@datenstrecke/ui/components/field";
import { Switch } from "@datenstrecke/ui/components/switch";

import { Section } from "./Section";

const RULES = [
  {
    name: "publish",
    label: t`Publishing a branch`,
    text: t`It takes the approval of somebody who has no commit on the branch, and a new one after each commit.`,
  },
  {
    name: "approval",
    label: t`Approving a snapshot`,
    text: t`Whoever started the run cannot decide about what waits in it.`,
  },
] as const;

/** What takes a second person. It is a part of the manifest, and the one on main counts. */
export function ReviewSettings() {
  const { branch, isMain, locked } = useEnvironment();
  const manifest = useManifest();
  const written = (manifest.value.review ?? {}) as Partial<Record<"publish" | "approval", boolean>>;
  const [publish, approval] = [written.publish === true, written.approval === true];
  const form = useAppForm({
    defaultValues: { publish, approval },
    onSubmit: ({ value }) =>
      manifest.change("Change what takes a second person", (files) => {
        // A rule that was never written down is only written down once it is on.
        const rules = Object.fromEntries(Object.entries(value).filter(([name, on]) => on || name in written));
        return manifestSet(files, ["review"], rules);
      }),
  });
  const same = useStore(form.store, (state) => state.isDefaultValue);
  // What is stored now replaces what was chosen, also after a save.
  useEffect(() => form.reset(), [form, publish, approval]);
  return (
    <Section
      title={t`A second person`}
      description={t`With one of these, nobody brings something into prod alone. At least two people have to hold the role for it: only an administrator of the instance can publish without a review.`}
      note={
        isMain ? (
          t`What stands here counts for every branch`
        ) : (
          <Trans>
            Stored in the manifest, as a commit on <Name>{branch}</Name>. It counts once it is published
          </Trans>
        )
      }
      action={t`Save`}
      blocked={locked}
      disabled={same || manifest.saving}
      form={form}
    >
      <FieldGroup className="gap-4">
        {RULES.map(({ name, label, text }) => (
          <form.Field key={name} name={name}>
            {(field) => (
              <Field orientation="horizontal">
                <FieldContent>
                  <FieldLabel htmlFor={`review-${name}`}>{label}</FieldLabel>
                  <FieldDescription>{text}</FieldDescription>
                </FieldContent>
                <Switch
                  id={`review-${name}`}
                  checked={field.state.value}
                  onCheckedChange={field.handleChange}
                  disabled={Boolean(locked)}
                />
              </Field>
            )}
          </form.Field>
        ))}
      </FieldGroup>
    </Section>
  );
}
