import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useEffect, useRef } from "react";

import { type FlowGraph, NodeTile } from "@/entities/flow";
import { Form, useAppForm } from "@/shared/form";
import { Button } from "@datenstrecke/ui/components/button";
import { Checkbox } from "@datenstrecke/ui/components/checkbox";
import { Textarea } from "@datenstrecke/ui/components/textarea";

import type { Proposal } from "../model/descriptions";

type Props = {
  proposals: Proposal[];
  graph: FlowGraph;
  onPick: (name: string) => void;
  onAnswer: (taken: Proposal[]) => void;
};

/** Descriptions of the model, before any of them is in the flow. Each can be changed or left out. */
export function Review({ proposals, graph, onPick, onAnswer }: Props) {
  const card = useRef<HTMLDivElement>(null);
  // The pane follows the end of an answer, but this is read from the top.
  useEffect(() => {
    // Newer browsers give back a promise, which React would take for a clean-up.
    card.current?.scrollIntoView({ block: "start" });
  }, []);
  const form = useAppForm({
    defaultValues: { items: proposals.map((item) => ({ ...item, taken: true })) },
    onSubmit: ({ value }) =>
      onAnswer(
        value.items
          .filter((item) => item.taken && item.text.trim())
          .map(({ node, column, text }) => ({ node, column, text: text.trim() })),
      ),
  });
  const nodes = [...Map.groupBy(proposals.keys(), (index) => proposals[index]?.node ?? "")];
  return (
    <div ref={card} className="scroll-mt-4 rounded-lg border bg-card text-sm shadow-xs">
      <Form form={form} aria-label={t`Proposed descriptions`}>
        <p className="px-3 py-2">
          <Trans>
            <span className="font-bold">Proposed descriptions.</span> Change what is wrong, and untick what you don't
            want.
          </Trans>
        </p>
        {nodes.map(([name, indexes]) => {
          const node = graph.byName[name];
          return (
            <fieldset key={name} className="space-y-2 border-t px-3 py-3">
              <legend className="sr-only">{name}</legend>
              <button
                type="button"
                className="flex max-w-full items-center gap-2 hover:underline"
                onClick={() => onPick(name)}
              >
                <NodeTile type={(node?.role === "dataset" ? node.kind : node?.type) || "table"} />
                <span className="truncate font-mono text-[0.8125rem] font-bold">{name}</span>
              </button>
              {[...indexes].map((index) => {
                const column = proposals[index]?.column;
                const label = column ? t`Description of ${name}.${column}` : t`Description of ${name}`;
                return (
                  <form.Field key={index} name={`items[${index}].taken`}>
                    {(taken) => (
                      <div className="flex items-start gap-2">
                        <Checkbox
                          className="mt-0.5"
                          aria-label={
                            column ? t`Take the description of ${name}.${column}` : t`Take the description of ${name}`
                          }
                          checked={taken.state.value}
                          onCheckedChange={(checked) => taken.handleChange(checked === true)}
                        />
                        <div className={`min-w-0 flex-1 space-y-1 ${taken.state.value ? "" : "opacity-60"}`}>
                          <span className={column ? "font-mono text-[0.8125rem]" : "text-xs text-muted-foreground"}>
                            {column || (node?.role === "dataset" ? t`The dataset` : t`The transform`)}
                          </span>
                          <form.Field name={`items[${index}].text`}>
                            {(text) => (
                              <Textarea
                                rows={1}
                                aria-label={label}
                                className="min-h-9 resize-none px-2 py-1.5"
                                value={text.state.value}
                                onChange={(event) => {
                                  text.handleChange(event.target.value);
                                  // Whoever writes into a text wants it.
                                  taken.handleChange(true);
                                }}
                              />
                            )}
                          </form.Field>
                        </div>
                      </div>
                    )}
                  </form.Field>
                );
              })}
            </fieldset>
          );
        })}
        <form.Subscribe selector={({ values }) => values.items.filter((item) => item.taken && item.text.trim()).length}>
          {(count) => (
            <div className="sticky -bottom-4 flex gap-2 rounded-b-lg border-t bg-card px-3 py-2">
              <Button type="submit" size="sm" disabled={!count}>
                {count === proposals.length ? t`Accept all ${count}` : t`Accept ${count} of ${proposals.length}`}
              </Button>
              <Button type="button" size="sm" variant="outline" onClick={() => onAnswer([])}>
                <Trans>Accept none</Trans>
              </Button>
            </div>
          )}
        </form.Subscribe>
      </Form>
    </div>
  );
}
