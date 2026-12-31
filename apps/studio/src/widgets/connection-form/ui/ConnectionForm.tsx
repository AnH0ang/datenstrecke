import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useMutation } from "@tanstack/react-query";
import { PlugZapIcon, WaypointsIcon } from "lucide-react";
import { useRef, useState } from "react";
import { toast } from "sonner";

import { errorCode, errorText } from "@/shared/api";
import { every, Form, key, required, useAppForm, withForm } from "@/shared/form";
import { Button } from "@datenstrecke/ui/components/button";
import { Checkbox } from "@datenstrecke/ui/components/checkbox";
import { Field, FieldDescription, FieldError, FieldGroup, FieldLabel } from "@datenstrecke/ui/components/field";
import { Label } from "@datenstrecke/ui/components/label";
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectLabel,
  SelectTrigger,
  SelectValue,
} from "@datenstrecke/ui/components/select";
import { SheetDescription, SheetFooter, SheetHeader, SheetTitle } from "@datenstrecke/ui/components/sheet";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@datenstrecke/ui/components/tabs";

import {
  type Connection,
  type ConnectionDraft,
  FRESH,
  type Kind,
  type Lent,
  movedOf,
  type Shapes,
  UNBOUND,
} from "../model/draft";
import { fieldLabel, fieldNeed, fieldOrder, placeOf, typeGroups, valueLabel } from "../model/connection-types";
import { LendingFields } from "./LendingFields";

type Props = {
  draft: ConnectionDraft;
  shapes: Shapes;
  /** What the form says about itself, below its title. */
  about: string;
  /** The shared connections that can stand in for settings of its own. */
  lent?: Lent[];
  /** For a shared connection: the projects that could use it. */
  projects?: string[];
  /** `anyway` says that a project may lose something. */
  onSave: (connection: Connection, anyway: boolean) => Promise<{ bindings: { kind: string }[] }>;
  onTest: (name: string, kind: Kind) => Promise<{ ok: boolean; error: string }>;
  onClose: () => void;
};

/** Adds a connection or changes one, with its binding for prod and the one for branches. */
export function ConnectionForm({
  draft: { known, ...connection },
  shapes,
  about,
  lent = [],
  projects,
  onSave,
  onTest,
  onClose,
}: Props) {
  const [kind, setKind] = useState<Kind>("prod");
  /** Whether what is being saved is tried out afterwards. */
  const testing = useRef(false);
  const anyway = useRef(false);
  const test = useMutation({
    mutationFn: (asked: { name: string; kind: Kind }) => onTest(asked.name, asked.kind),
    onSuccess: ({ ok }, asked) => {
      if (!ok) return;
      toast.success(t`Saved, and ${asked.name} works in ${asked.kind}`);
      onClose();
    },
  });
  const save = useMutation({
    mutationFn: (value: Connection) => onSave(value, anyway.current),
    onSuccess: ({ bindings }, { name }) => {
      const tested = bindings.find((item) => item.kind === kind) ?? bindings[0];
      if (testing.current && tested) return test.mutate({ name, kind: tested.kind as Kind });
      toast.success(t`Saved. The next build uses it`);
      return onClose();
    },
  });
  const failure = test.data && !test.data.ok ? test.data.error : test.isError ? errorText(test.error) : undefined;
  const submit = (options: { tested?: boolean; anyway?: boolean } = {}) => {
    testing.current = options.tested ?? false;
    anyway.current = options.anyway ?? false;
    test.reset();
    void form.handleSubmit();
  };
  const form = useAppForm({ defaultValues: connection, onSubmit: ({ value }) => save.mutate(value) });
  return (
    <Form form={form} className="flex h-full min-h-0 flex-col">
      <SheetHeader>
        <SheetTitle>
          {known ? t`Edit ${connection.name}` : projects ? t`Add a shared connection` : t`Add a connection`}
        </SheetTitle>
        <SheetDescription>{about}</SheetDescription>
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
        {projects && <LendingFields form={form} projects={projects} />}
        <Tabs value={kind} onValueChange={(next) => setKind(next as typeof kind)}>
          <TabsList className="w-full">
            <TabsTrigger value="prod">prod</TabsTrigger>
            <TabsTrigger value="dev">
              <Trans>Branches</Trans>
            </TabsTrigger>
          </TabsList>
          {(["prod", "dev"] as const).map((side) => (
            <TabsContent key={side} value={side} className="pt-3">
              <BindingFields
                form={form}
                kind={side}
                shapes={shapes}
                lent={lent.filter((item) => item.bindings.some((binding) => binding.kind === side))}
              />
            </TabsContent>
          ))}
        </Tabs>
      </FieldGroup>
      {(save.isError || failure) && (
        <div className="max-h-40 overflow-auto border-t px-5 py-3">
          {save.isError ? (
            <>
              <FieldError>{errorText(save.error)}</FieldError>
              {errorCode(save.error) === "in_use" && (
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  className="mt-2"
                  onClick={() => submit({ anyway: true })}
                >
                  <Trans>Save anyway</Trans>
                </Button>
              )}
            </>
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
          onClick={() => submit({ tested: true })}
        >
          <PlugZapIcon /> {test.isPending ? t`Testing…` : t`Save and test`}
        </Button>
        <Button
          type="submit"
          disabled={save.isPending || test.isPending}
          onClick={() => {
            testing.current = false;
            anyway.current = false;
          }}
        >
          <Trans>Save</Trans>
        </Button>
      </SheetFooter>
    </Form>
  );
}

/** How a shared connection stands in the list of types, beside the types themselves. */
const SHARED = "shared:";

const BindingFields = withForm({
  defaultValues: FRESH,
  props: { kind: "prod", shapes: {}, lent: [] } as { kind: Kind; shapes: Shapes; lent: Lent[] },
  render: ({ form, kind, shapes, lent }) => (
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
        const shape = side.shared ? undefined : shapes[side.type];
        const chosen = lent.find((item) => item.name === side.shared);
        const place = chosen?.bindings.find((binding) => binding.kind === kind);
        const moved = movedOf(side, shapes);
        const fields = fieldOrder(Object.entries(shape?.properties ?? {})).filter(
          ([name]) => name !== "type" && fieldNeed(side.type, name, side.values) !== "hidden",
        );
        return (
          <FieldGroup className="gap-4">
            <Field>
              <FieldLabel>
                <Trans>Type</Trans>
              </FieldLabel>
              <Select
                value={side.shared ? `${SHARED}${side.shared}` : side.type}
                onValueChange={(next) => {
                  const shared = next.startsWith(SHARED) ? next.slice(SHARED.length) : "";
                  handleChange({ ...UNBOUND, bound: true, type: shared ? UNBOUND.type : next, shared });
                }}
              >
                <SelectTrigger aria-label={t`Type`}>
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {(lent.length > 0 || side.shared) && (
                    <SelectGroup>
                      <SelectLabel>
                        <Trans>Kept by an administrator</Trans>
                      </SelectLabel>
                      {[...new Set([...lent.map((item) => item.name), side.shared])].filter(Boolean).map((name) => (
                        <SelectItem key={name} value={`${SHARED}${name}`}>
                          <WaypointsIcon /> {name}
                        </SelectItem>
                      ))}
                    </SelectGroup>
                  )}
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
            {side.shared && (
              <FieldDescription>
                {chosen
                  ? [chosen.description, place && `${place.type}: ${placeOf(place.config)}`].filter(Boolean).join(" · ")
                  : t`This project may no longer use it.`}{" "}
                <Trans>Its settings and secrets are kept in one place for several projects.</Trans>
              </FieldDescription>
            )}
            {fields.map(([name, property]) => {
              const needed =
                (shape?.required?.includes(name) || fieldNeed(side.type, name, side.values) === "required") &&
                !property.writeOnly;
              const kept = property.writeOnly && side.secrets.includes(name);
              const shared = {
                id: `${kind}-${name}`,
                label: fieldLabel(name),
                description:
                  kept && moved
                    ? t`The connection leads somewhere else now, and nobody gets a secret that was not meant for them.`
                    : property.description ||
                      (property.writeOnly &&
                        t`Written once and never shown. It appears in no file, log or fingerprint.`),
              };
              const placeholder = !kept
                ? String(property.default ?? "")
                : moved
                  ? t`Enter it again`
                  : t`•••••••• set, leave empty to keep it`;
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
                    if (property.type === "boolean") {
                      return (
                        <Label className="items-start leading-snug font-normal">
                          <Checkbox
                            checked={field.state.value === "true"}
                            onCheckedChange={(on) => field.handleChange(on === true ? "true" : "")}
                          />
                          <span>
                            {shared.label}
                            <span className="block text-muted-foreground">{shared.description}</span>
                          </span>
                        </Label>
                      );
                    }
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
            {side.type === "local" && !side.shared && (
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
