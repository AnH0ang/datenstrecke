import { Badge } from "@datenstrecke/ui/components/badge";
import { Button } from "@datenstrecke/ui/components/button";
import { Field, FieldDescription, FieldError, FieldGroup, FieldLabel } from "@datenstrecke/ui/components/field";
import { Input } from "@datenstrecke/ui/components/input";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetFooter,
  SheetHeader,
  SheetTitle,
} from "@datenstrecke/ui/components/sheet";
import { ToggleGroup, ToggleGroupItem } from "@datenstrecke/ui/components/toggle-group";
import cronstrue from "cronstrue";
import { XIcon } from "lucide-react";

import { graphDerive, manifestSet, useFlowDocument } from "@/entities/flow";
import { useManifest } from "@/features/file-save";
import { every, Form, identifier, required, useAppForm } from "@/shared/form";
import { Combobox } from "@/shared/kit";

export type Draft = { name: string; cron: string; timezone: string; build: string[]; params: Record<string, string> };
/** A dataset that a trigger can build. */
export type Target = { name: string; kind: string };

export function inWords(cron: string): string | null {
  try {
    return cronstrue.toString(cron, { use24HourTimeFormat: true, throwExceptionOnParseError: true });
  } catch {
    return null;
  }
}

// Only some browsers list UTC themselves.
const ZONES = [...new Set(["UTC", ...Intl.supportedValuesOf("timeZone")])].map((name) => ({ value: name }));
const COMMON = { hourly: "0 * * * *", daily: "0 5 * * *", weekly: "0 5 * * 1", monthly: "0 3 1 * *" };

const EMPTY: Draft = { name: "", cron: "", timezone: "UTC", build: [], params: {} };

type Props = {
  draft: Draft | null;
  /** The datasets of the branch. Empty while they are not known. */
  targets: Target[];
  onClose: () => void;
};

export const TriggerSheet = ({ draft, ...props }: Props) => (
  <Sheet open={draft !== null} onOpenChange={(open) => !open && props.onClose()}>
    <SheetContent className="sm:max-w-120">
      <TriggerForm draft={draft ?? EMPTY} {...props} />
    </SheetContent>
  </Sheet>
);

/** It is there only while the sheet is open, so it starts with the draft every time. */
function TriggerForm({ draft, targets, onClose }: Props & { draft: Draft }) {
  const manifest = useManifest();
  const files = useFlowDocument((state) => state.files);
  const fresh = draft.name === "";
  const triggers = (manifest.value.triggers ?? {}) as Record<string, unknown>;
  // Looked up with every render, because the manifest can arrive after the name was typed.
  const taken = (name: string) => (fresh && name in triggers ? `${name} exists already` : undefined);
  const form = useAppForm({
    defaultValues: draft,
    onSubmit: ({ value: { name, params, ...rest } }) => {
      const written = { ...rest, ...(Object.keys(params).length ? { params } : {}) };
      manifest.change(
        `${fresh ? "Add" : "Change"} the trigger ${name}`,
        (all) => manifestSet(all, ["triggers", name], written),
        onClose,
      );
    },
  });
  // A trigger names datasets. The transforms that write them run as far as they are stale.
  const known: Target[] = targets.length
    ? targets
    : graphDerive(files)
        .nodes.filter((node) => node.role === "dataset")
        .map((node) => ({ name: node.name, kind: node.kind }));
  return (
    <Form form={form} className="flex h-full min-h-0 flex-col">
      <SheetHeader>
        <SheetTitle>{fresh ? "New trigger" : `Edit ${draft.name}`}</SheetTitle>
        <SheetDescription>
          A trigger is part of the manifest. It starts builds in prod once the branch is published.
        </SheetDescription>
      </SheetHeader>
      <FieldGroup className="min-h-0 flex-1 overflow-auto p-5">
        <form.AppField name="name" validators={{ onSubmit: every(required, identifier) }}>
          {(field) => (
            <field.TextField
              id="trigger-name"
              label="Name"
              error={taken(field.state.value)}
              disabled={!fresh}
              className="font-mono"
              placeholder="weekly_scores"
            />
          )}
        </form.AppField>
        <form.Field name="cron">
          {(field) => {
            const cron = field.state.value;
            const words = inWords(cron);
            const wrong = cron !== "" && !words;
            return (
              <Field data-invalid={wrong}>
                <FieldLabel htmlFor="cron">Schedule</FieldLabel>
                <ToggleGroup
                  type="single"
                  variant="outline"
                  size="sm"
                  value={Object.entries(COMMON).find(([, common]) => common === cron)?.[0] ?? ""}
                  onValueChange={(name) => name && field.handleChange(COMMON[name as keyof typeof COMMON])}
                >
                  {Object.keys(COMMON).map((name) => (
                    <ToggleGroupItem key={name} value={name} className="capitalize">
                      {name}
                    </ToggleGroupItem>
                  ))}
                </ToggleGroup>
                <Input
                  id="cron"
                  aria-invalid={wrong}
                  value={cron}
                  onChange={(event) => field.handleChange(event.target.value)}
                  onBlur={field.handleBlur}
                  className="font-mono"
                  placeholder="0 5 * * 1"
                />
                {wrong ? (
                  <FieldError>Five fields: minute, hour, day, month, weekday</FieldError>
                ) : (
                  <FieldDescription>{words ?? "Minute, hour, day, month, weekday"}</FieldDescription>
                )}
              </Field>
            );
          }}
        </form.Field>
        <form.Field name="timezone">
          {(field) => (
            <Field>
              <FieldLabel>Time zone</FieldLabel>
              <Combobox mono={false} value={field.state.value} onChange={field.handleChange} options={ZONES} />
            </Field>
          )}
        </form.Field>
        <form.Field name="build">
          {(field) => (
            <Field>
              <FieldLabel>Datasets to build</FieldLabel>
              {field.state.value.length > 0 && (
                <div className="flex flex-wrap gap-1.5">
                  {field.state.value.map((name) => (
                    <Badge key={name} variant="secondary" className="gap-1 font-mono font-normal">
                      {name}
                      <button
                        type="button"
                        aria-label={`Remove ${name}`}
                        onClick={() => field.handleChange((chosen) => chosen.filter((item) => item !== name))}
                      >
                        <XIcon className="size-3" />
                      </button>
                    </Badge>
                  ))}
                </div>
              )}
              <Combobox
                value=""
                onChange={(name) => field.handleChange((chosen) => [...new Set([...chosen, name])])}
                options={known
                  .filter((target) => !field.state.value.includes(target.name))
                  .map((target) => ({ value: target.name, hint: target.kind }))}
                placeholder="Add a dataset"
              />
              <FieldDescription>
                Every dataset they come from is brought up to date as well. A model is retrained only when it is named
                here.
              </FieldDescription>
            </Field>
          )}
        </form.Field>
      </FieldGroup>
      <SheetFooter className="flex-row justify-end">
        <Button type="button" variant="outline" onClick={onClose}>
          Cancel
        </Button>
        <form.Subscribe
          selector={({ values: { name, cron, build } }) =>
            name !== "" && !taken(name) && inWords(cron) !== null && build.length > 0
          }
        >
          {(ready) => (
            <Button type="submit" disabled={!ready || manifest.saving}>
              Save to the branch
            </Button>
          )}
        </form.Subscribe>
      </SheetFooter>
    </Form>
  );
}
