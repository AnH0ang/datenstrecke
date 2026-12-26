import cronstrue from "cronstrue";
import { XIcon } from "lucide-react";
import { useEffect, useState } from "react";

import { graphDerive, manifestSet, useFlowDocument } from "@/entities/flow";
import { useManifest } from "@/features/file-save";
import { Chip, Combobox } from "@/shared/kit";
import { Button } from "@/shared/ui/button";
import { Field, FieldDescription, FieldError, FieldGroup, FieldLabel } from "@/shared/ui/field";
import { Input } from "@/shared/ui/input";
import { Sheet, SheetContent, SheetDescription, SheetFooter, SheetHeader, SheetTitle } from "@/shared/ui/sheet";
import { ToggleGroup, ToggleGroupItem } from "@/shared/ui/toggle-group";

export type Draft = { name: string; cron: string; timezone: string; build: string[]; params: Record<string, string> };

export function inWords(cron: string): string | null {
  try {
    return cronstrue.toString(cron, { use24HourTimeFormat: true, throwExceptionOnParseError: true });
  } catch {
    return null;
  }
}

const COMMON = { hourly: "0 * * * *", daily: "0 5 * * *", weekly: "0 5 * * 1", monthly: "0 3 1 * *" };

export function TriggerSheet({ draft, nodes, onClose }: { draft: Draft | null; nodes: string[]; onClose: () => void }) {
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
  const known = nodes.length ? nodes : graphDerive(files).nodes.map((node) => node.name);
  return (
    <Sheet open={draft !== null} onOpenChange={(open) => !open && onClose()}>
      <SheetContent className="data-[side=right]:sm:max-w-[480px]">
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
            <SheetTitle>
              {fresh ? (
                "New trigger"
              ) : (
                <>
                  Edit <span className="font-mono">{draft?.name}</span>
                </>
              )}
            </SheetTitle>
            <SheetDescription>
              A trigger is part of the manifest. It starts builds in prod once the branch is published.
            </SheetDescription>
          </SheetHeader>
          <FieldGroup className="flex-1 overflow-auto px-8">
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
                  <ToggleGroupItem key={name} value={name}>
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
              <FieldLabel>Nodes to build</FieldLabel>
              <div className="flex flex-wrap gap-1.5">
                {value.build.map((name) => (
                  <Chip key={name}>
                    {name}
                    <button
                      type="button"
                      aria-label={`Remove ${name}`}
                      onClick={() => setValue({ ...value, build: value.build.filter((item) => item !== name) })}
                    >
                      <XIcon className="size-3" />
                    </button>
                  </Chip>
                ))}
              </div>
              <Combobox
                value=""
                onChange={(name) => setValue({ ...value, build: [...new Set([...value.build, name])] })}
                options={known.filter((name) => !value.build.includes(name)).map((name) => ({ value: name }))}
                placeholder="Add a node"
              />
              <FieldDescription>
                Everything they need is brought up to date as well. A model is retrained only when it is named here.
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
