import { Button } from "@datenstrecke/ui/components/button";
import { Field, FieldGroup, FieldLabel } from "@datenstrecke/ui/components/field";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@datenstrecke/ui/components/select";
import { SheetDescription, SheetFooter, SheetHeader, SheetTitle } from "@datenstrecke/ui/components/sheet";

import { useEnvironment } from "@/entities/environment";
import { type Files, manifestSet, type Value } from "@/entities/flow";
import { useManifest } from "@/features/file-save";
import { type Check, every, Form, identifier, required, useAppForm } from "@/shared/form";

export type ParameterDraft = {
  known: boolean;
  name: string;
  type: string;
  value: string;
  description: string;
  prod: string;
  dev: string;
};

const TYPES = ["string", "int", "float", "bool", "date", "datetime"];
const VALUES = [
  ["value", "Default"],
  ["prod", "In prod"],
  ["dev", "On branches"],
] as const;

const isNumber = (type: string) => type === "int" || type === "float";
const typed = (type: string, text: string): unknown =>
  isNumber(type) ? Number(text) : type === "bool" ? text === "true" : text;

/** A text can be left over from another type, which its input then does not show. */
const suits =
  (type: string): Check =>
  ({ value }) => {
    if (!value) return undefined;
    if (isNumber(type) && !Number.isFinite(Number(value))) return "Enter a number";
    if (type === "date" && !/^\d{4,}-\d\d-\d\d$/.test(value)) return "Enter a date";
    if (type === "bool" && value !== "true" && value !== "false") return "Enter true or false";
    return undefined;
  };

/** Adds a parameter or changes one, with its values for prod and for branches. */
export function ParameterForm({
  draft: { known, ...parameter },
  onClose,
}: {
  draft: ParameterDraft;
  onClose: () => void;
}) {
  const { branch } = useEnvironment();
  const manifest = useManifest();
  const environments = (manifest.value.environments ?? {}) as Record<string, { params?: Value }>;
  const form = useAppForm({
    defaultValues: parameter,
    onSubmit: ({ value: { name, type, value, description, prod, dev } }) =>
      manifest.change(
        `Set the parameter ${name}`,
        (before) => {
          let after: Files = manifestSet(before, ["params", name], {
            type,
            default: typed(type, value),
            ...(description ? { description } : {}),
          });
          for (const [kind, text] of [
            ["prod", prod],
            ["dev", dev],
          ] as const) {
            const existing = environments[kind]?.params?.[name];
            if (text !== "") after = manifestSet(after, ["environments", kind, "params", name], typed(type, text));
            else if (existing !== undefined)
              after = manifestSet(after, ["environments", kind, "params", name], undefined);
          }
          return after;
        },
        onClose,
      ),
  });
  return (
    <Form form={form} className="flex h-full min-h-0 flex-col">
      <SheetHeader>
        <SheetTitle>{known ? `Edit ${parameter.name}` : "Add a parameter"}</SheetTitle>
        <SheetDescription>One commit on {branch}. prod uses it after you publish.</SheetDescription>
      </SheetHeader>
      <FieldGroup className="min-h-0 flex-1 overflow-auto p-5">
        <form.AppField name="name" validators={{ onSubmit: every(required, identifier) }}>
          {(field) => (
            <field.TextField
              id="param-name"
              label="Name"
              disabled={known}
              className="font-mono"
              placeholder="train_start"
            />
          )}
        </form.AppField>
        <form.Field name="type">
          {({ state: { value: type }, handleChange }) => (
            <>
              <Field>
                <FieldLabel>Type</FieldLabel>
                <Select value={type} onValueChange={handleChange}>
                  <SelectTrigger aria-label="Type">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {TYPES.map((item) => (
                      <SelectItem key={item} value={item}>
                        {item}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </Field>
              {VALUES.map(([name, label]) => (
                <form.AppField
                  key={name}
                  name={name}
                  validators={{ onSubmit: name === "value" ? every(required, suits(type)) : suits(type) }}
                >
                  {(field) => (
                    <field.TextField
                      id={`param-${name}`}
                      label={label}
                      description={name === "value" ? undefined : "Empty uses the default."}
                      type={type === "date" ? "date" : isNumber(type) ? "number" : "text"}
                      step="any"
                      placeholder={type === "bool" ? "true or false" : ""}
                    />
                  )}
                </form.AppField>
              ))}
            </>
          )}
        </form.Field>
        <form.AppField name="description">
          {(field) => <field.TextField id="param-about" label="Description" />}
        </form.AppField>
      </FieldGroup>
      <SheetFooter className="flex-row justify-end">
        <Button type="button" variant="outline" onClick={onClose}>
          Cancel
        </Button>
        <form.Subscribe selector={(state) => !state.values.name}>
          {(empty) => (
            <Button type="submit" disabled={empty || manifest.saving}>
              Save to the branch
            </Button>
          )}
        </form.Subscribe>
      </SheetFooter>
    </Form>
  );
}
