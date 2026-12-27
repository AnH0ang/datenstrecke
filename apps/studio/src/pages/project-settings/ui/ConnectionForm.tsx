import { Button } from "@datenstrecke/ui/components/button";
import { Field, FieldDescription, FieldError, FieldGroup, FieldLabel } from "@datenstrecke/ui/components/field";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@datenstrecke/ui/components/select";
import { SheetDescription, SheetFooter, SheetHeader, SheetTitle } from "@datenstrecke/ui/components/sheet";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@datenstrecke/ui/components/tabs";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { CloudIcon, DatabaseIcon, FolderIcon, type LucideIcon, PlugIcon } from "lucide-react";
import { toast } from "sonner";

import { useEnvironment } from "@/entities/environment";
import { connectionListOptions, connectionSetMutation, errorText } from "@/shared/api";
import { every, Form, key, required, useAppForm, withForm } from "@/shared/form";

const TYPES: Record<string, { label: string; icon: LucideIcon }> = {
  local: { label: "Folder on the server", icon: FolderIcon },
  s3: { label: "Amazon S3 or compatible", icon: CloudIcon },
  gcs: { label: "Google Cloud Storage", icon: CloudIcon },
  azure: { label: "Azure Blob Storage", icon: CloudIcon },
  database: { label: "Database", icon: DatabaseIcon },
};
type Property = { description?: string; default?: unknown; writeOnly?: boolean; title?: string };
/** The fields of each type of connection, from the JSON Schema of the server. */
export type Shapes = Record<string, { properties: Record<string, Property>; required?: string[] }>;
export type Side = { bound: boolean; type: string; values: Record<string, string>; secrets: string[] };
type Connection = { name: string; description: string; prod: Side; dev: Side };
export type ConnectionDraft = Connection & { known: boolean };

export const UNBOUND: Side = { bound: false, type: "s3", values: {}, secrets: [] };

const bindingOf = (side: Side) =>
  side.bound
    ? { type: side.type, ...Object.fromEntries(Object.entries(side.values).filter(([, value]) => value !== "")) }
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
  const save = useMutation({
    ...connectionSetMutation(),
    onSuccess: () => {
      toast.success("Saved. The next build uses it");
      onClose();
      void client.invalidateQueries({ queryKey: connectionListOptions({ path }).queryKey });
    },
  });
  const form = useAppForm({
    defaultValues: connection,
    onSubmit: ({ value: { name, description, prod, dev } }) =>
      save.mutate({ path: { ...path, name }, body: { description, prod: bindingOf(prod), dev: bindingOf(dev) } }),
  });
  return (
    <Form form={form} className="flex h-full min-h-0 flex-col">
      <SheetHeader>
        <SheetTitle>{known ? `Edit ${connection.name}` : "Add a connection"}</SheetTitle>
        <SheetDescription>Stored on the server and used at once. Flow files refer to it by name only.</SheetDescription>
      </SheetHeader>
      <FieldGroup className="min-h-0 flex-1 overflow-auto p-5">
        <form.AppField name="name" validators={{ onSubmit: every(required, key) }}>
          {(field) => (
            <field.TextField
              id="connection-name"
              label="Name"
              disabled={known}
              className="font-mono"
              placeholder="lake"
            />
          )}
        </form.AppField>
        <form.AppField name="description">
          {(field) => <field.TextField id="connection-about" label="Description" />}
        </form.AppField>
        <Tabs defaultValue="prod">
          <TabsList className="w-full">
            <TabsTrigger value="prod">prod</TabsTrigger>
            <TabsTrigger value="dev">Branches</TabsTrigger>
          </TabsList>
          {(["prod", "dev"] as const).map((kind) => (
            <TabsContent key={kind} value={kind} className="pt-3">
              <BindingFields form={form} kind={kind} shapes={shapes} />
            </TabsContent>
          ))}
        </Tabs>
        {save.isError && <FieldError>{errorText(save.error)}</FieldError>}
      </FieldGroup>
      <SheetFooter className="flex-row justify-end">
        <Button type="button" variant="outline" onClick={onClose}>
          Cancel
        </Button>
        <Button type="submit" disabled={save.isPending}>
          Save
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
                  ? "Without a binding here, no branch can write to it by accident."
                  : "Not used in prod."}
              </p>
              <Button type="button" size="sm" variant="outline" onClick={() => handleChange({ ...side, bound: true })}>
                Bind it {kind === "dev" ? "for branches" : "in prod"}
              </Button>
            </div>
          );
        }
        const shape = shapes[side.type];
        const fields = Object.entries(shape?.properties ?? {}).filter(([name]) => name !== "type");
        return (
          <FieldGroup className="gap-4">
            <Field>
              <FieldLabel>Type</FieldLabel>
              <Select
                value={side.type}
                onValueChange={(type) => handleChange({ ...side, type, values: {}, secrets: [] })}
              >
                <SelectTrigger aria-label="Type">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {Object.keys(shapes).map((type) => {
                    const { label, icon: Icon } = TYPES[type] ?? { label: type, icon: PlugIcon };
                    return (
                      <SelectItem key={type} value={type}>
                        <Icon /> {label}
                      </SelectItem>
                    );
                  })}
                </SelectContent>
              </Select>
            </Field>
            {fields.map(([name, property]) => {
              const needed = shape?.required?.includes(name) && !property.writeOnly;
              const shared = {
                id: `${kind}-${name}`,
                label: (name.charAt(0).toUpperCase() + name.slice(1)).replaceAll("_", " "),
                description:
                  property.description ||
                  (property.writeOnly && "Written once and never shown. It appears in no file, log or fingerprint."),
                placeholder:
                  property.writeOnly && side.secrets.includes(name) ? "•••••••• set, leave empty to keep it" : "",
              };
              return (
                <form.AppField
                  key={name}
                  name={`${kind}.values.${name}`}
                  validators={{ onSubmit: needed ? required : undefined }}
                >
                  {(field) =>
                    name === "service_account_key" ? (
                      <field.TextAreaField {...shared} rows={3} className="font-mono text-xs" />
                    ) : (
                      <field.TextField {...shared} type={property.writeOnly ? "password" : "text"} autoComplete="off" />
                    )
                  }
                </form.AppField>
              );
            })}
            {side.type === "local" && (
              <FieldDescription>Relative to the data folder of this project on the server.</FieldDescription>
            )}
            <Button
              type="button"
              size="sm"
              variant="ghost"
              className="self-start text-muted-foreground"
              onClick={() => handleChange(UNBOUND)}
            >
              Remove this binding
            </Button>
          </FieldGroup>
        );
      }}
    </form.Field>
  ),
});
