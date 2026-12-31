import { plural, t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { cn } from "cn";
import { ArrowRightIcon, TriangleAlertIcon } from "lucide-react";

import {
  type Carried,
  type ColumnEdit,
  columnCarry,
  columnEdits,
  columnRename,
  columnsKnown,
  type FlowGraph,
  flowName,
  type Known,
  NodeIcon,
  sourcesOf,
} from "@/entities/flow";
import { every, Form, required, useAppForm, useStore } from "@/shared/form";
import { Code, Combobox } from "@/shared/kit";
import { Alert, AlertDescription } from "@datenstrecke/ui/components/alert";
import { Button } from "@datenstrecke/ui/components/button";
import { Checkbox } from "@datenstrecke/ui/components/checkbox";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@datenstrecke/ui/components/dialog";
import { Field, FieldLabel } from "@datenstrecke/ui/components/field";
import { Label } from "@datenstrecke/ui/components/label";

/**
 * What is replaced: a column wherever it is named, one of a dataset with everything after it, or what still has the
 * old name after a column got a new one.
 */
export type Replacing =
  | { kind: "find"; column: string }
  | { kind: "rename"; dataset: string; column: string }
  | { kind: "carry"; dataset: string; column: string; to: string; known: Known };

type Props = {
  replacing: Replacing | null;
  graph: FlowGraph;
  /** The flow that is open, or empty for all of them. */
  flow: string;
  known: Known;
  onClose: () => void;
  onSubmit: (edits: ColumnEdit[]) => void;
};

export const ReplaceDialog = ({ replacing, ...props }: Props) => (
  <Dialog open={replacing !== null} onOpenChange={(open) => !open && props.onClose()}>
    <DialogContent className="flex max-h-[85vh] flex-col sm:max-w-2xl">
      {replacing && <ReplaceForm replacing={replacing} {...props} />}
    </DialogContent>
  </Dialog>
);

const TITLES = {
  find: [
    "Find and replace a column",
    "Every place in the flows that names it. Texts with the same word are left alone.",
  ],
  rename: [t`Rename a column`, t`The new name goes along through everything that comes after.`],
  carry: [t`Carry the new name on`, t`These places still have the old one. Each step after them is followed too.`],
} as const;

/** Two texts of this length stand below each other, so that they can be compared. */
const LONG = 24;

const keyOf = (edit: ColumnEdit) => `${edit.path.join(".")}${"key" in edit ? ":key" : ""}`;

/** Of a text over several lines, only the ones that change. */
function changed(before: string, after: string): [string, string][] {
  const [old, now] = [before.split("\n"), after.split("\n")];
  return old.flatMap((line, at): [string, string][] =>
    line === now[at] ? [] : [[line.trim(), (now[at] ?? "").trim()]],
  );
}

function ReplaceForm({ replacing, graph, flow, known, onClose, onSubmit }: Props & { replacing: Replacing }) {
  const { kind } = replacing;
  const [title, description] = TITLES[kind];
  const plan = (from: string, to: string, everywhere: boolean): Carried => {
    if (!from) return { edits: [], notes: [] };
    if (kind === "find") return { edits: columnEdits(graph, from, to, everywhere ? "" : flow), notes: [] };
    const carried = columnCarry(graph, replacing.dataset, from, to, kind === "carry" ? replacing.known : known);
    if (kind === "carry") return carried;
    return { ...carried, edits: [...(columnRename(graph, replacing.dataset, from, to) ?? []), ...carried.edits] };
  };
  const form = useAppForm({
    defaultValues: {
      from: replacing.column,
      to: kind === "carry" ? replacing.to : "",
      everywhere: true,
      skipped: [] as string[],
    },
    onSubmit: ({ value }) => {
      const { edits } = plan(value.from, value.to.trim(), value.everywhere);
      onSubmit(edits.filter((edit) => !value.skipped.includes(keyOf(edit))));
      onClose();
    },
  });
  const { from, to: typed, everywhere, skipped } = useStore(form.store, (state) => state.values);
  const to = typed.trim();
  // Without a new name, the list still says where the column is.
  const { edits, notes } = plan(from, to || "…", everywhere);
  const chosen = edits.filter((edit) => !skipped.includes(keyOf(edit)));
  const sources = kind === "find" ? sourcesOf(graph, known.schemas, from) : [];
  const taken = to
    ? Object.entries(known.schemas).filter(
        ([dataset, schema]) => from in schema && to in schema && (kind === "find" || dataset === replacing.dataset),
      )
    : [];
  const nodes = [...new Set(edits.map((edit) => edit.node))];
  const other = ({ value }: { value: string }) => (value.trim() === from ? t`This is the name that it has` : undefined);
  return (
    <Form form={form} className="flex min-h-0 flex-col gap-4">
      <DialogHeader>
        <DialogTitle>{title}</DialogTitle>
        <DialogDescription>{description}</DialogDescription>
      </DialogHeader>
      <div className="grid grid-cols-[1fr_auto_1fr] items-start gap-3">
        <form.Field name="from">
          {(field) => (
            <Field>
              <FieldLabel htmlFor="column-from">
                <Trans>Column</Trans>
              </FieldLabel>
              <Combobox
                free
                id="column-from"
                value={field.state.value}
                onChange={field.handleChange}
                options={columnsKnown(known.schemas).map((value) => ({ value }))}
                placeholder={t`Choose a column`}
                disabled={kind !== "find"}
              />
            </Field>
          )}
        </form.Field>
        <ArrowRightIcon className="mt-9.5 size-4 text-muted-foreground" aria-hidden />
        <form.AppField name="to" validators={{ onChange: every(required, other) }}>
          {(field) => (
            <field.TextField
              id="column-to"
              label={t`New name`}
              className="font-mono"
              autoFocus={from !== ""}
              disabled={kind === "carry"}
            />
          )}
        </form.AppField>
      </div>
      {kind === "find" && flow && (
        <form.Field name="everywhere">
          {(field) => (
            <Label className="font-normal">
              <Checkbox checked={field.state.value} onCheckedChange={(on) => field.handleChange(on === true)} />
              <Trans>
                Also in the other flows, not only in{" "}
                <span className="font-mono text-[0.8125rem]">{flowName(flow)}</span>
              </Trans>
            </Label>
          )}
        </form.Field>
      )}
      {(sources.length > 0 || taken.length > 0 || notes.length > 0) && (
        <Alert>
          <TriangleAlertIcon />
          <AlertDescription>
            {sources.length > 0 && (
              <p>
                <Trans>Read from a connection:</Trans>{" "}
                {sources.map(({ name }, index) => (
                  <span key={name}>
                    {index > 0 && ", "}
                    <Code>{name}</Code>
                  </span>
                ))}
                {". "}
                <Trans>
                  The column keeps the name <Code>{from}</Code> there. Leave out the places that read it, or rename the
                  column in a first step.
                </Trans>
              </p>
            )}
            {taken.map(([dataset]) => (
              <p key={dataset}>
                <Trans>
                  <Code>{dataset}</Code> already has a column <Code>{to}</Code>.
                </Trans>
              </p>
            ))}
            {notes.map(({ node, message }) => (
              <p key={`${node}${message}`}>
                <Code>{node}</Code>: {message}.
              </p>
            ))}
          </AlertDescription>
        </Alert>
      )}
      <div className="min-h-24 flex-1 overflow-auto rounded-lg border bg-card">
        {edits.length === 0 && (
          <p className="p-6 text-center text-sm text-muted-foreground">
            {from ? (
              <Trans>
                Nothing names <Code>{from}</Code>
              </Trans>
            ) : (
              t`Choose a column to see where it is used`
            )}
          </p>
        )}
        {nodes.map((node) => (
          <section key={node} className="border-b last:border-b-0">
            <h3 className="flex items-center gap-2 bg-secondary/60 px-3 py-1.5 font-mono text-[0.8125rem] font-bold">
              <NodeIcon type={graph.byName[node]?.kind || (graph.byName[node]?.type ?? "")} className="size-3.5" />
              {node}
            </h3>
            {edits
              .filter((edit) => edit.node === node)
              .map((edit) => {
                const key = keyOf(edit);
                return (
                  <Label key={key} className="items-start gap-3 px-3 py-2 font-normal hover:bg-accent">
                    <Checkbox
                      className="mt-0.5"
                      checked={!skipped.includes(key)}
                      onCheckedChange={(on) =>
                        form.setFieldValue("skipped", on ? skipped.filter((item) => item !== key) : [...skipped, key])
                      }
                    />
                    <span className="w-36 shrink-0 text-xs leading-5 text-muted-foreground">{edit.label}</span>
                    <span className="min-w-0 flex-1 font-mono text-[0.8125rem] leading-5 wrap-break-word">
                      {changed(edit.before, edit.after).map(([before, after], index) => (
                        <span key={index} className="block">
                          {to ? (
                            <>
                              <del className={cn("text-destructive-ink", before.length > LONG && "block")}>
                                {before}
                              </del>{" "}
                              <ins className={cn("text-success-ink no-underline", before.length > LONG && "block")}>
                                {after}
                              </ins>
                            </>
                          ) : (
                            before
                          )}
                        </span>
                      ))}
                    </span>
                  </Label>
                );
              })}
          </section>
        ))}
      </div>
      <DialogFooter className="items-center">
        <span className="mr-auto text-sm text-muted-foreground">
          <Trans>Undo brings the old name back.</Trans>
        </span>
        <Button type="button" variant="outline" onClick={onClose}>
          <Trans>Cancel</Trans>
        </Button>
        <Button type="submit" disabled={!to || to === from || !chosen.length}>
          {chosen.length ? t`Replace ${plural(chosen.length, { one: "# place", other: "# places" })}` : t`Replace`}
        </Button>
      </DialogFooter>
    </Form>
  );
}
