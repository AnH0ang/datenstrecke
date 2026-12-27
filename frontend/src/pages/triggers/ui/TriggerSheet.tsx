import cronstrue from "cronstrue";
import { XIcon } from "lucide-react";
import { useEffect, useState } from "react";

import { graphDerive, manifestSet, useFlowDocument } from "@/entities/flow";
import { useManifest } from "@/features/file-save";
import { Combobox } from "@/shared/kit";
import { Badge } from "@/shared/ui/badge";
import { Button } from "@/shared/ui/button";
import { Field, FieldDescription, FieldError, FieldGroup, FieldLabel } from "@/shared/ui/field";
import { Input } from "@/shared/ui/input";
import { Sheet, SheetContent, SheetDescription, SheetFooter, SheetHeader, SheetTitle } from "@/shared/ui/sheet";
import { ToggleGroup, ToggleGroupItem } from "@/shared/ui/toggle-group";

export type Draft = { name: string; cron: string; timezone: string; build: string[]; params: Record<string, string> };
/** A data node that a trigger can build. */
export type Target = { name: string; kind: string };

export function inWords(cron: string): string | null {
  try {
    return cronstrue.toString(cron, { use24HourTimeFormat: true, throwExceptionOnParseError: true });
  } catch {
    return null;
  }
}

const COMMON = { hourly: "0 * * * *", daily: "0 5 * * *", weekly: "0 5 * * 1", monthly: "0 3 1 * *" };

export function TriggerSheet({
  draft,
  targets,
  onClose,
}: {
  draft: Draft | null;
  /** The data nodes of the branch. Empty while they are not known. */
  targets: Target[];
  onClose: () => void;
}) {
  const manifest = useManifest();
  const files = useFlowDocument((state) => state.files);
  const [value, setValue] = useState<Draft>({ name: "", cron: "", timezone: "UTC", build: [], params: {} });
  useEffect(() => {
    if (draft) setValue(draft);
  }, [draft]);
  const fresh = draft?.name === "";
  const words = inWords(value.cron);
  const triggers = (manifest.value.triggers ?? {}) as Record<string, unknown>;
  const taken = fresh && value.name in triggers;
  // A trigger names data nodes. The transforms that write them run as far as they are stale.
  const known: Target[] = targets.length
    ? targets
    : graphDerive(files)
        .nodes.filter((node) => node.role === "data")
        .map((node) => ({ name: node.name, kind: node.kind }));
  return (
    <Sheet open={draft !== null} onOpenChange={(open) => !open && onClose()}>
      <SheetContent className="sm:max-w-120">
        <form
          className="flex h-full flex-col"
          onSubmit={(event) => {
            event.preventDefault();
            const { name, params, ...rest } = value;
            const written = { ...rest, ...(Object.keys(params).length ? { params } : {}) };
            manifest.change(
              `${fresh ? "Add" : "Change"} the trigger ${name}`,
              (all) => manifestSet(all, ["triggers", name], written),
              onClose,
            );
          }}
        >
          <SheetHeader>
            <SheetTitle>{fresh ? "New trigger" : `Edit ${draft?.name ?? ""}`}</SheetTitle>
            <SheetDescription>
              A trigger is part of the manifest. It starts builds in prod once the branch is published.
            </SheetDescription>
          </SheetHeader>
          <FieldGroup className="flex-1 overflow-auto px-4">
            <Field data-invalid={taken}>
              <FieldLabel htmlFor="trigger-name">Name</FieldLabel>
              <Input
                id="trigger-name"
                required
                pattern="[a-z][a-z0-9_]*"
                disabled={!fresh}
                value={value.name}
                onChange={(event) => setValue({ ...value, name: event.target.value })}
                className="font-mono"
                placeholder="weekly_scores"
              />
              {taken && <FieldError>{value.name} exists already</FieldError>}
            </Field>
            <Field data-invalid={value.cron !== "" && !words}>
              <FieldLabel htmlFor="cron">Schedule</FieldLabel>
              <ToggleGroup
                type="single"
                variant="outline"
                size="sm"
                value={Object.entries(COMMON).find(([, cron]) => cron === value.cron)?.[0] ?? ""}
                onValueChange={(name) => name && setValue({ ...value, cron: COMMON[name as keyof typeof COMMON] })}
              >
                {Object.keys(COMMON).map((name) => (
                  <ToggleGroupItem key={name} value={name} className="capitalize">
                    {name}
                  </ToggleGroupItem>
                ))}
              </ToggleGroup>
              <Input
                id="cron"
                required
                value={value.cron}
                onChange={(event) => setValue({ ...value, cron: event.target.value })}
                className="font-mono"
                placeholder="0 5 * * 1"
              />
              {value.cron && !words ? (
                <FieldError>Five fields: minute, hour, day, month, weekday</FieldError>
              ) : (
                <FieldDescription>{words ?? "Minute, hour, day, month, weekday"}</FieldDescription>
              )}
            </Field>
            <Field>
              <FieldLabel>Time zone</FieldLabel>
              <Combobox
                mono={false}
                value={value.timezone}
                onChange={(timezone) => setValue({ ...value, timezone })}
                options={["UTC", ...Intl.supportedValuesOf("timeZone")].map((name) => ({ value: name }))}
              />
            </Field>
            <Field>
              <FieldLabel>Data nodes to build</FieldLabel>
              <div className="flex flex-wrap gap-1.5">
                {value.build.map((name) => (
                  <Badge key={name} variant="secondary" className="gap-1 font-mono font-normal">
                    {name}
                    <button
                      type="button"
                      aria-label={`Remove ${name}`}
                      onClick={() => setValue({ ...value, build: value.build.filter((item) => item !== name) })}
                    >
                      <XIcon className="size-3" />
                    </button>
                  </Badge>
                ))}
              </div>
              <Combobox
                value=""
                onChange={(name) => setValue({ ...value, build: [...new Set([...value.build, name])] })}
                options={known
                  .filter((target) => !value.build.includes(target.name))
                  .map((target) => ({ value: target.name, hint: target.kind }))}
                placeholder="Add a data node"
              />
              <FieldDescription>
                Every data node they come from is brought up to date as well. A model is retrained only when it is named
                here.
              </FieldDescription>
            </Field>
          </FieldGroup>
          <SheetFooter className="flex-row justify-end">
            <Button type="button" variant="outline" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" disabled={!value.name || !words || !value.build.length || taken || manifest.saving}>
              Save to the branch
            </Button>
          </SheetFooter>
        </form>
      </SheetContent>
    </Sheet>
  );
}
