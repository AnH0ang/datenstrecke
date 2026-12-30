import { PlusIcon, SlidersHorizontalIcon } from "lucide-react";
import { useState } from "react";

import { useEnvironment } from "@/entities/environment";
import { graphDerive, manifestSet, useFlowDocument, type Value } from "@/entities/flow";
import { useManifest } from "@/features/file-save";
import { ActionButton, Confirm, EmptyState, Loaded, MarkdownLine, Name, Page, PageHeader } from "@/shared/kit";
import { Card } from "@/shared/ui/card";
import { Sheet, SheetContent } from "@/shared/ui/sheet";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/shared/ui/table";
import { textOf } from "@/shared/lib/text";

import { type ParameterDraft, ParameterForm } from "./ParameterForm";

const EMPTY: ParameterDraft = {
  known: false,
  name: "",
  type: "string",
  value: "",
  description: "",
  prod: "",
  dev: "",
};

const shown = (value: unknown) => (value === undefined || value === null ? "" : textOf(value));

export function ParametersSettings() {
  const { branch, locked } = useEnvironment();
  const manifest = useManifest();
  const files = useFlowDocument((state) => state.files);
  const [draft, setDraft] = useState<ParameterDraft | null>(null);
  const [deleting, setDeleting] = useState<string | null>(null);
  const params = (manifest.value.params ?? {}) as Record<string, Value>;
  const environments = (manifest.value.environments ?? {}) as Record<string, { params?: Value }>;
  /** The datasets and transforms whose settings name the parameter. */
  const users = (name: string) =>
    graphDerive(files)
      .nodes.filter((node) => JSON.stringify(node.value).includes(`\${params.${name}}`))
      .map((node) => node.name);
  const add = (
    <ActionButton blocked={locked} onClick={() => setDraft(EMPTY)}>
      <PlusIcon /> Add parameter
    </ActionButton>
  );
  return (
    <Page>
      <PageHeader
        title="Parameters"
        description={
          <>
            Values that expressions use as <Name>{"${params.name}"}</Name>. What uses a value is rebuilt when the value
            changes. Stored in the manifest on <Name>{branch}</Name>.
          </>
        }
        actions={add}
      />
      <Loaded query={manifest.query}>
        {() =>
          Object.keys(params).length ? (
            <Card className="overflow-hidden py-0">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Parameter</TableHead>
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
                        <TableCell>
                          <div className="font-mono text-[0.8125rem] font-bold">{name}</div>
                          <div className="text-xs text-muted-foreground">
                            <MarkdownLine text={shown(param.description)} />
                          </div>
                        </TableCell>
                        <TableCell className="text-muted-foreground">{shown(param.type)}</TableCell>
                        <TableCell className="font-mono text-[0.8125rem]">{shown(param.default)}</TableCell>
                        <TableCell className="font-mono text-[0.8125rem]">
                          {over("prod") || <span className="font-sans text-sm text-muted-foreground">Default</span>}
                        </TableCell>
                        <TableCell className="font-mono text-[0.8125rem]">
                          {over("dev") || <span className="font-sans text-sm text-muted-foreground">Default</span>}
                        </TableCell>
                        <TableCell className="space-x-1 text-right">
                          <ActionButton
                            size="sm"
                            variant="ghost"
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
                            Edit
                          </ActionButton>
                          <ActionButton size="sm" variant="ghost" blocked={locked} onClick={() => setDeleting(name)}>
                            Delete
                          </ActionButton>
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
        <SheetContent className="sm:max-w-120">
          {draft && <ParameterForm draft={draft} onClose={() => setDraft(null)} />}
        </SheetContent>
      </Sheet>
      <Confirm
        open={deleting !== null}
        onOpenChange={() => setDeleting(null)}
        title={`Delete the parameter ${deleting ?? ""}?`}
        description={
          deleting && users(deleting).length
            ? `These datasets and transforms use it and will have an error: ${users(deleting).join(", ")}`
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
