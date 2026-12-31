import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { PlusIcon, SlidersHorizontalIcon } from "lucide-react";
import { useState } from "react";

import { useEnvironment } from "@/entities/environment";
import { graphDerive, manifestSet, useFlowDocument, type Value } from "@/entities/flow";
import { useManifest } from "@/features/file-save";
import { ActionButton, Confirm, EmptyState, Loaded, MarkdownLine, Name, Page, PageHeader } from "@/shared/kit";
import { Card } from "@datenstrecke/ui/components/card";
import { Sheet, SheetContent } from "@datenstrecke/ui/components/sheet";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@datenstrecke/ui/components/table";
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

/** How an expression names a parameter. In a text of its own, it would be read as a place for a value. */
const EXPRESSION = "${params.name}";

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
      <PlusIcon /> <Trans>Add parameter</Trans>
    </ActionButton>
  );
  return (
    <Page>
      <PageHeader
        title={t`Parameters`}
        description={
          <Trans>
            Values that expressions use as <Name>{EXPRESSION}</Name>. What uses a value is rebuilt when the value
            changes. Stored in the manifest on <Name>{branch}</Name>.
          </Trans>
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
                    <TableHead>
                      <Trans>Parameter</Trans>
                    </TableHead>
                    <TableHead>
                      <Trans>Type</Trans>
                    </TableHead>
                    <TableHead>
                      <Trans>Default</Trans>
                    </TableHead>
                    <TableHead>prod</TableHead>
                    <TableHead>
                      <Trans>Branches</Trans>
                    </TableHead>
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
                          {over("prod") || (
                            <span className="font-sans text-sm text-muted-foreground">
                              <Trans>Default</Trans>
                            </span>
                          )}
                        </TableCell>
                        <TableCell className="font-mono text-[0.8125rem]">
                          {over("dev") || (
                            <span className="font-sans text-sm text-muted-foreground">
                              <Trans>Default</Trans>
                            </span>
                          )}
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
                            <Trans>Edit</Trans>
                          </ActionButton>
                          <ActionButton size="sm" variant="ghost" blocked={locked} onClick={() => setDeleting(name)}>
                            <Trans>Delete</Trans>
                          </ActionButton>
                        </TableCell>
                      </TableRow>
                    );
                  })}
                </TableBody>
              </Table>
            </Card>
          ) : (
            <EmptyState icon={SlidersHorizontalIcon} title={t`No parameters yet`} action={add}>
              <Trans>
                A parameter gives one value a name, such as the first day of the training data, and may differ between
                prod and branches.
              </Trans>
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
        title={t`Delete the parameter ${deleting ?? ""}?`}
        description={
          deleting && users(deleting).length
            ? t`These datasets and transforms use it and will have an error: ${users(deleting).join(", ")}`
            : t`No open flow uses it.`
        }
        action={t`Delete`}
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
