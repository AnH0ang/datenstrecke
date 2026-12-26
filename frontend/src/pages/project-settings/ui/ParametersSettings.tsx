import { PencilIcon, PlusIcon, SlidersHorizontalIcon, Trash2Icon } from "lucide-react";
import { useState } from "react";

import { useEnvironment } from "@/entities/environment";
import { type Files, graphDerive, manifestSet, useFlowDocument, type Value } from "@/entities/flow";
import { useManifest } from "@/features/file-save";
import { ActionButton, Confirm, EmptyState, IconButton, Loaded, Page, PageHeader } from "@/shared/kit";
import { Button } from "@/shared/ui/button";
import { Card } from "@/shared/ui/card";
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/shared/ui/field";
import { Input } from "@/shared/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/shared/ui/select";
import { Sheet, SheetContent, SheetDescription, SheetFooter, SheetHeader, SheetTitle } from "@/shared/ui/sheet";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/shared/ui/table";
import { textOf } from "@/shared/lib/text";

const TYPES = ["string", "int", "float", "bool", "date", "datetime"];
type Draft = {
  known: boolean;
  name: string;
  type: string;
  value: string;
  description: string;
  prod: string;
  dev: string;
};
const EMPTY: Draft = { known: false, name: "", type: "string", value: "", description: "", prod: "", dev: "" };

const typed = (type: string, text: string): unknown =>
  type === "int" || type === "float" ? Number(text) : type === "bool" ? text === "true" : text;
const shown = (value: unknown) => (value === undefined || value === null ? "" : textOf(value));

export function ParametersSettings() {
  const { branch, locked } = useEnvironment();
  const manifest = useManifest();
  const files = useFlowDocument((state) => state.files);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [deleting, setDeleting] = useState<string | null>(null);
  const params = (manifest.value.params ?? {}) as Record<string, Value>;
  const environments = (manifest.value.environments ?? {}) as Record<string, { params?: Value }>;
  const users = (name: string) =>
    graphDerive(files)
      .nodes.filter((node) => JSON.stringify(node.value).includes(`\${params.${name}}`))
      .map((node) => node.name);

  const save = ({ name, type, value, description, prod, dev }: Draft) =>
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
      () => setDraft(null),
    );
  const add = (
    <ActionButton blocked={locked} onClick={() => setDraft(EMPTY)}>
      <PlusIcon /> Add parameter
    </ActionButton>
  );
  return (
    <Page>
      <PageHeader
        title="Parameters"
        description={`Values that expressions use as \${params.name}. A node is rebuilt when a value it uses changes. Stored in the manifest on ${branch}.`}
        actions={add}
      />
      <Loaded query={manifest.query}>
        {() =>
          Object.keys(params).length ? (
            <Card className="overflow-hidden py-0">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead className="pl-5">Parameter</TableHead>
                    <TableHead>Type</TableHead>
                    <TableHead>Default</TableHead>
                    <TableHead>prod</TableHead>
                    <TableHead>Branches</TableHead>
                    <TableHead className="w-24" />
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {Object.entries(params).map(([name, param]) => {
                    const over = (kind: string) => shown(environments[kind]?.params?.[name]);
                    return (
                      <TableRow key={name} className="h-14">
                        <TableCell className="pl-5">
                          <div className="font-mono text-[13px] font-medium">{name}</div>
                          <div className="text-xs text-muted-foreground">{shown(param.description)}</div>
                        </TableCell>
                        <TableCell className="text-muted-foreground">{shown(param.type)}</TableCell>
                        <TableCell className="font-mono text-[13px]">{shown(param.default)}</TableCell>
                        <TableCell className="font-mono text-[13px]">
                          {over("prod") || <span className="text-muted-foreground">default</span>}
                        </TableCell>
                        <TableCell className="font-mono text-[13px]">
                          {over("dev") || <span className="text-muted-foreground">default</span>}
                        </TableCell>
                        <TableCell className="text-right whitespace-nowrap">
                          <IconButton
                            label="Edit"
                            blocked={locked}
                            onClick={() =>
                              setDraft({
                                known: true,
                                name,
                                type: shown(param.type),
                                value: shown(param.default),
                                description: shown(param.description),
                                prod: over("prod"),
                                dev: over("dev"),
                              })
                            }
                          >
                            <PencilIcon />
                          </IconButton>
                          <IconButton label="Delete" blocked={locked} onClick={() => setDeleting(name)}>
                            <Trash2Icon />
                          </IconButton>
                        </TableCell>
                      </TableRow>
                    );
                  })}
                </TableBody>
              </Table>
            </Card>
          ) : (
            <EmptyState icon={SlidersHorizontalIcon} title="No parameters yet" action={add}>
              A parameter gives one value a name, such as the first day of the training data, and may differ between
              prod and branches.
            </EmptyState>
          )
        }
      </Loaded>
      <Sheet open={draft !== null} onOpenChange={(open) => !open && setDraft(null)}>
        <SheetContent className="data-[side=right]:sm:max-w-[480px]">
          {draft && (
            <form
              className="flex h-full flex-col"
              onSubmit={(event) => {
                event.preventDefault();
                save(draft);
              }}
            >
              <SheetHeader>
                <SheetTitle>
                  {draft.known ? (
                    <>
                      Edit <span className="font-mono">{draft.name}</span>
                    </>
                  ) : (
                    "Add a parameter"
                  )}
                </SheetTitle>
                <SheetDescription>One commit on {branch}. prod uses it after you publish.</SheetDescription>
              </SheetHeader>
              <FieldGroup className="flex-1 overflow-auto px-8">
                <Field>
                  <FieldLabel htmlFor="param-name">Name</FieldLabel>
                  <Input
                    id="param-name"
                    required
                    pattern="[a-z][a-z0-9_]*"
                    disabled={draft.known}
                    value={draft.name}
                    onChange={(event) => setDraft({ ...draft, name: event.target.value })}
                    className="font-mono"
                    placeholder="train_start"
                  />
                </Field>
                <Field>
                  <FieldLabel>Type</FieldLabel>
                  <Select value={draft.type} onValueChange={(type) => setDraft({ ...draft, type })}>
                    <SelectTrigger aria-label="Type">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      {TYPES.map((type) => (
                        <SelectItem key={type} value={type}>
                          {type}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </Field>
                {(
                  [
                    ["value", "Default"],
                    ["prod", "In prod"],
                    ["dev", "On branches"],
                  ] as const
                ).map(([key, label]) => (
                  <Field key={key}>
                    <FieldLabel htmlFor={`param-${key}`}>{label}</FieldLabel>
                    <Input
                      id={`param-${key}`}
                      required={key === "value"}
                      type={
                        draft.type === "date"
                          ? "date"
                          : draft.type === "int" || draft.type === "float"
                            ? "number"
                            : "text"
                      }
                      step="any"
                      value={draft[key]}
                      onChange={(event) => setDraft({ ...draft, [key]: event.target.value })}
                      placeholder={draft.type === "bool" ? "true or false" : ""}
                    />
                    {key !== "value" && <FieldDescription>Empty uses the default.</FieldDescription>}
                  </Field>
                ))}
                <Field>
                  <FieldLabel htmlFor="param-about">Description</FieldLabel>
                  <Input
                    id="param-about"
                    value={draft.description}
                    onChange={(event) => setDraft({ ...draft, description: event.target.value })}
                  />
                </Field>
              </FieldGroup>
              <SheetFooter className="flex-row justify-end">
                <Button type="button" variant="outline" onClick={() => setDraft(null)}>
                  Cancel
                </Button>
                <Button type="submit" disabled={!draft.name || manifest.saving}>
                  Save to the branch
                </Button>
              </SheetFooter>
            </form>
          )}
        </SheetContent>
      </Sheet>
      <Confirm
        open={deleting !== null}
        onOpenChange={() => setDeleting(null)}
        title={
          <>
            Delete the parameter <span className="font-mono">{deleting}</span>?
          </>
        }
        description={
          deleting && users(deleting).length
            ? `These nodes use it and will have an error: ${users(deleting).join(", ")}`
            : "No open flow uses it."
        }
        action="Delete"
        destructive
        onConfirm={() =>
          deleting &&
          manifest.change(`Delete the parameter ${deleting}`, (before) =>
            (["prod", "dev"] as const).reduce(
              (after, kind) =>
                environments[kind]?.params?.[deleting] === undefined
                  ? after
                  : manifestSet(after, ["environments", kind, "params", deleting], undefined),
              manifestSet(before, ["params", deleting], undefined),
            ),
          )
        }
      />
    </Page>
  );
}
