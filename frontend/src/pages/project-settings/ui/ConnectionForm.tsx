import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { PlugZapIcon } from "lucide-react";
import { useRef, useState } from "react";
import { toast } from "sonner";

import { useEnvironment } from "@/entities/environment";
import { connectionListOptions, connectionSetMutation, connectionTestMutation, errorText } from "@/shared/api";
import { every, Form, key, required, useAppForm, withForm } from "@/shared/form";
import { Button } from "@/shared/ui/button";
import { Field, FieldDescription, FieldError, FieldGroup, FieldLabel } from "@/shared/ui/field";
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectLabel,
  SelectTrigger,
  SelectValue,
} from "@/shared/ui/select";
import { SheetDescription, SheetFooter, SheetHeader, SheetTitle } from "@/shared/ui/sheet";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/shared/ui/tabs";

import { fieldLabel, fieldNeed, typeGroups, type Values, valueLabel } from "../model/connection-types";

type Property = {
  type?: string;
  description?: string;
  default?: string | number;
  writeOnly?: boolean;
  enum?: string[];
  format?: string;
};
/** The fields of each type of connection, from the JSON Schema of the server. */
export type Shapes = Record<string, { properties: Record<string, Property>; required?: string[] }>;
export type Side = { bound: boolean; type: string; values: Values; secrets: string[] };
type Connection = { name: string; description: string; prod: Side; dev: Side };
export type ConnectionDraft = Connection & { known: boolean };

export const UNBOUND: Side = { bound: false, type: "s3", values: {}, secrets: [] };

/** The binding as the server wants it. What is empty, or belongs to another sign-in, stays out. */
const bindingOf = ({ bound, type, values }: Side) =>
  bound
    ? {
        type,
        ...Object.fromEntries(
          Object.entries(values)
            .filter(([name, value]) => value !== "" && fieldNeed(type, name, values) !== "hidden")
            .map(([name, value]) => [
              name,
              Array.isArray(value) ? Object.fromEntries(value.filter(([key]) => key.trim() !== "")) : value,
            ]),
        ),
      }
    : null;

/** Adds a connection or changes one, with its binding for prod and the one for branches. */
export function ConnectionForm({
  draft: { known, ...connection },
  shapes,
  onClose,
}: {
  draft: ConnectionDraft;
  shapes: Shapes;
  onClose: () => void;
}) {
  const { path } = useEnvironment();
  const client = useQueryClient();
  const [kind, setKind] = useState<"prod" | "dev">("prod");
  /** Whether what is being saved is tried out afterwards. */
  const testing = useRef(false);
  const refresh = () => client.invalidateQueries({ queryKey: connectionListOptions({ path }).queryKey });
  const test = useMutation({
    ...connectionTestMutation(),
    onSuccess: ({ ok }, { path: { name }, body }) => {
      void refresh();
      if (!ok) return;
      toast.success(t`Saved, and ${name} works in ${body.kind}`);
      onClose();
    },
  });
  const save = useMutation({
    ...connectionSetMutation(),
    onSuccess: ({ bindings }, { path: { name } }) => {
      void refresh();
      const tested = bindings.find((item) => item.kind === kind) ?? bindings[0];
      if (testing.current && tested)
        return test.mutate({ path: { ...path, name }, body: { kind: tested.kind as "prod" | "dev" } });
      toast.success(t`Saved. The next build uses it`);
      return onClose();
    },
  });
  const failure = test.data && !test.data.ok ? test.data.error : test.isError ? errorText(test.error) : undefined;
  const submit = (tested: boolean) => {
    testing.current = tested;
    test.reset();
    void form.handleSubmit();
  };
  const form = useAppForm({
    defaultValues: connection,
    onSubmit: ({ value: { name, description, prod, dev } }) =>
      save.mutate({ path: { ...path, name }, body: { description, prod: bindingOf(prod), dev: bindingOf(dev) } }),
  });
  return (
    <Form form={form} className="flex h-full min-h-0 flex-col">
      <SheetHeader>
        <SheetTitle>{known ? t`Edit ${connection.name}` : t`Add a connection`}</SheetTitle>
        <SheetDescription>
          <Trans>Stored on the server and used at once. Flow files refer to it by name only.</Trans>
        </SheetDescription>
      </SheetHeader>
      <FieldGroup className="min-h-0 flex-1 overflow-auto p-5">
        <form.AppField name="name" validators={{ onSubmit: every(required, key) }}>
          {(field) => (
            <field.TextField
              id="connection-name"
              label={t`Name`}
              disabled={known}
              className="font-mono"
              placeholder="lake"
            />
          )}
        </form.AppField>
        <form.AppField name="description">
          {(field) => <field.TextField id="connection-about" label={t`Description`} />}
        </form.AppField>
        <Tabs value={kind} onValueChange={(next) => setKind(next as typeof kind)}>
          <TabsList className="w-full">
            <TabsTrigger value="prod">prod</TabsTrigger>
            <TabsTrigger value="dev">
              <Trans>Branches</Trans>
            </TabsTrigger>
          </TabsList>
          {(["prod", "dev"] as const).map((side) => (
            <TabsContent key={side} value={side} className="pt-3">
              <BindingFields form={form} kind={side} shapes={shapes} />
            </TabsContent>
          ))}
        </Tabs>
      </FieldGroup>
      {(save.isError || failure) && (
        <div className="max-h-40 overflow-auto border-t px-5 py-3">
          {save.isError ? (
            <FieldError>{errorText(save.error)}</FieldError>
          ) : (
            <>
              <p className="text-sm font-bold">
                <Trans>Saved, but it does not work</Trans>
              </p>
              <FieldError className="wrap-break-word">{failure}</FieldError>
            </>
          )}
        </div>
      )}
      <SheetFooter className="flex-row flex-wrap justify-end">
        <Button type="button" variant="outline" onClick={onClose}>
          <Trans>Cancel</Trans>
        </Button>
        <Button
          type="button"
          variant="outline"
          disabled={save.isPending || test.isPending}
          onClick={() => submit(true)}
        >
          <PlugZapIcon /> {test.isPending ? t`Testing…` : t`Save and test`}
        </Button>
        <Button
          type="submit"
          disabled={save.isPending || test.isPending}
          onClick={() => {
            testing.current = false;
          }}
        >
          <Trans>Save</Trans>
        </Button>
      </SheetFooter>
    </Form>
  );
}

const BindingFields = withForm({
  defaultValues: { name: "", description: "", prod: UNBOUND, dev: UNBOUND } as Connection,
  props: { kind: "prod", shapes: {} } as { kind: "prod" | "dev"; shapes: Shapes },
  render: ({ form, kind, shapes }) => (
    <form.Field name={kind}>
      {({ state: { value: side }, handleChange }) => {
        if (!side.bound) {
          return (
            <div className="space-y-3 rounded-lg border border-dashed p-4 text-center text-sm text-muted-foreground">
              <p>
                {kind === "dev"
                  ? t`Without a binding here, no branch can write to it by accident.`
                  : t`Not used in prod.`}
              </p>
              <Button type="button" size="sm" variant="outline" onClick={() => handleChange({ ...side, bound: true })}>
                {kind === "dev" ? t`Bind it for branches` : t`Bind it in prod`}
              </Button>
            </div>
          );
        }
        const shape = shapes[side.type];
        const fields = Object.entries(shape?.properties ?? {}).filter(
          ([name]) => name !== "type" && fieldNeed(side.type, name, side.values) !== "hidden",
        );
        return (
          <FieldGroup className="gap-4">
            <Field>
              <FieldLabel>
                <Trans>Type</Trans>
              </FieldLabel>
              <Select
                value={side.type}
                onValueChange={(type) => handleChange({ ...side, type, values: {}, secrets: [] })}
              >
                <SelectTrigger aria-label={t`Type`}>
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {typeGroups(Object.keys(shapes)).map(({ title, types }) => (
                    <SelectGroup key={title}>
                      <SelectLabel>{title}</SelectLabel>
                      {types.map(({ type, label, icon: Icon }) => (
                        <SelectItem key={type} value={type}>
                          <Icon /> {label}
                        </SelectItem>
                      ))}
                    </SelectGroup>
                  ))}
                </SelectContent>
              </Select>
            </Field>
            {fields.map(([name, property]) => {
              const needed =
                (shape?.required?.includes(name) || fieldNeed(side.type, name, side.values) === "required") &&
                !property.writeOnly;
              const shared = {
                id: `${kind}-${name}`,
                label: fieldLabel(name),
                description:
                  property.description ||
                  (property.writeOnly && t`Written once and never shown. It appears in no file, log or fingerprint.`),
              };
              const kept = property.writeOnly && side.secrets.includes(name);
              const placeholder = kept ? t`•••••••• set, leave empty to keep it` : String(property.default ?? "");
              return (
                <form.AppField
                  key={name}
                  name={`${kind}.values.${name}`}
                  validators={{
                    onSubmit: needed
                      ? ({ value }) =>
                          typeof value === "string" || !value ? required({ value: value ?? "" }) : undefined
                      : undefined,
                  }}
                >
                  {(field) => {
                    if (property.type === "object") return <field.PairsField {...shared} add={t`Add a header`} />;
                    if (property.enum) {
                      const options = property.enum.map((value) => ({ value, label: valueLabel(name, value) }));
                      return <field.SelectField {...shared} options={options} fallback={String(property.default)} />;
                    }
                    return property.format === "multiline" ? (
                      <field.TextAreaField
                        {...shared}
                        placeholder={placeholder}
                        rows={3}
                        className="font-mono text-xs"
                      />
                    ) : (
                      <field.TextField
                        {...shared}
                        placeholder={placeholder}
                        type={property.writeOnly ? "password" : "text"}
                        autoComplete="off"
                      />
                    );
                  }}
                </form.AppField>
              );
            })}
            {side.type === "local" && (
              <FieldDescription>
                <Trans>Relative to the data folder of this project on the server.</Trans>
              </FieldDescription>
            )}
            <Button
              type="button"
              size="sm"
              variant="ghost"
              className="self-start text-muted-foreground"
              onClick={() => handleChange(UNBOUND)}
            >
              <Trans>Remove this binding</Trans>
            </Button>
          </FieldGroup>
        );
      }}
    </form.Field>
  ),
});
