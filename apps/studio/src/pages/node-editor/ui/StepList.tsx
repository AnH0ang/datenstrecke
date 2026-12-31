import { plural, t } from "@lingui/core/macro";
import { Plural, Trans } from "@lingui/react/macro";
import { ClipboardPasteIcon, EllipsisIcon, XIcon } from "lucide-react";
import { type ClipboardEvent, type KeyboardEvent, useState } from "react";

import { NameDialog } from "@/shared/form";
import { IconButton, Sortable } from "@/shared/kit";
import { textOf } from "@/shared/lib/text";
import { Button } from "@datenstrecke/ui/components/button";
import { DropdownMenu, DropdownMenuContent, DropdownMenuTrigger } from "@datenstrecke/ui/components/dropdown-menu";
import type { ColumnInfo } from "@/widgets/node-form";

import { runsOf } from "../model/steps";
import type { Steps } from "../model/use-steps";
import { StepActions } from "./StepActions";
import { StepAdd } from "./StepAdd";
import { StepCard } from "./StepCard";
import { StepGroup } from "./StepGroup";

/** The input and the steps in their order. */
export function StepList({
  steps,
  input,
  columns,
  counts,
  isBroken,
  locked,
}: {
  steps: Steps;
  /** The dataset that the first step reads. */
  input: string;
  /** The columns that a new step can use. */
  columns: ColumnInfo[];
  /** How many columns there are after each step. */
  counts: number[];
  isBroken: (index: number) => boolean;
  locked: boolean;
}) {
  const [collapsed, setCollapsed] = useState<string[]>([]);
  const [grouping, setGrouping] = useState<number[] | null>(null);
  const runs = runsOf(steps.ops);
  const visible = runs
    .filter((run) => !collapsed.includes(run.group))
    .flatMap((run) => steps.ids.slice(run.start, run.end + 1));
  const card = (index: number) => (
    <StepCard
      key={steps.ids[index]}
      steps={steps}
      index={index}
      columns={counts[index] ?? 0}
      broken={isBroken(index)}
      locked={locked}
      onGroup={setGrouping}
    />
  );

  // Menus and dialogs hang elsewhere on the page, but their events arrive here too.
  const here = (event: KeyboardEvent | ClipboardEvent) =>
    event.currentTarget.contains(event.target as Node) && !(event.target instanceof HTMLInputElement);
  /** The steps that the keyboard means: those that are picked, or else the open one. */
  const chosen = steps.picked.length ? steps.picked : steps.at >= 0 ? [steps.at] : [];
  const onCopy = (event: ClipboardEvent) => {
    if (!here(event) || !chosen.length || String(getSelection())) return;
    event.preventDefault();
    event.clipboardData.setData("text/plain", steps.text(chosen));
  };
  const onPaste = (event: ClipboardEvent) => {
    if (!here(event) || locked) return;
    event.preventDefault();
    steps.paste(event.clipboardData.getData("text/plain"));
  };
  const onKeyDown = (event: KeyboardEvent) => {
    if (!here(event) || !(event.target as HTMLElement).dataset.step) return;
    if (event.key === "Escape") steps.pick([]);
    if (locked || !chosen.length) return;
    const mod = event.metaKey || event.ctrlKey;
    if (event.key === "Delete" || event.key === "Backspace") steps.remove(chosen);
    else if (mod && event.key === "d") steps.duplicate(chosen);
    else if (event.key === "d") {
      const off = chosen.every((index) => steps.ops[index]?.enabled === false);
      steps.set(chosen, { enabled: off ? undefined : false });
    } else if (mod && event.key === "g") setGrouping(chosen);
    else return;
    event.preventDefault();
  };

  return (
    // The list only listens to keys that its buttons get.
    // oxlint-disable-next-line jsx-a11y/no-static-element-interactions
    <div
      className="flex h-full flex-col gap-2 overflow-auto p-4"
      onCopy={onCopy}
      onPaste={onPaste}
      onKeyDown={onKeyDown}
    >
      {steps.picked.length > 1 && (
        <div className="sticky top-0 z-20 flex items-center gap-1 rounded-lg border bg-popover py-1 pr-1 pl-3 text-sm shadow-sm">
          <span className="font-bold" role="status">
            <Trans>
              <Plural value={steps.picked.length} one="# step" other="# steps" /> picked
            </Trans>
          </span>
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button variant="ghost" size="icon-xs" aria-label={t`More for the picked steps`} className="ml-auto">
                <EllipsisIcon />
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end" className="min-w-44">
              <StepActions steps={steps} indexes={steps.picked} locked={locked} onGroup={setGrouping} />
            </DropdownMenuContent>
          </DropdownMenu>
          <IconButton size="icon-xs" label={t`Pick none`} onClick={() => steps.pick([])}>
            <XIcon />
          </IconButton>
        </div>
      )}
      <button
        type="button"
        aria-current={steps.at === -1}
        onClick={() => steps.open(-1)}
        className="flex items-center gap-3 rounded-lg border bg-card p-3 text-left text-sm hover:bg-accent aria-current:shadow-sm aria-current:on-main"
      >
        <span className="text-muted-foreground">
          <Trans>Input</Trans>
        </span>
        <span className="truncate font-mono text-[0.8125rem]">{input || t`not chosen`}</span>
      </button>
      <Sortable ids={visible} onMove={steps.drop}>
        {runs.map((run) => {
          if (!run.group) return card(run.start);
          const indexes = [...steps.ops.keys()].slice(run.start, run.end + 1);
          const closed = collapsed.includes(run.group);
          return (
            <StepGroup
              key={`${run.group}-${steps.ids[run.start]}`}
              steps={steps}
              name={run.group}
              indexes={indexes}
              broken={indexes.some(isBroken)}
              collapsed={closed}
              locked={locked}
              onCollapse={() =>
                setCollapsed(closed ? collapsed.filter((name) => name !== run.group) : [...collapsed, run.group])
              }
              onGroup={setGrouping}
            >
              {indexes.map(card)}
            </StepGroup>
          );
        })}
      </Sortable>
      {!locked && (
        <div className="flex flex-wrap gap-2">
          <StepAdd steps={steps} columns={columns} />
          <Button
            variant="outline"
            size="sm"
            title={t`Paste copied steps after the open one`}
            onClick={() => void navigator.clipboard.readText().then(steps.paste)}
          >
            <ClipboardPasteIcon /> <Trans>Paste</Trans>
          </Button>
        </div>
      )}
      <NameDialog
        free
        open={grouping !== null}
        onClose={() => setGrouping(null)}
        title={plural(grouping?.length ?? 0, { one: "Group # step", other: "Group # steps" })}
        description={t`Steps next to each other with the same group are shown in one frame. It changes nothing in the data.`}
        initial={textOf(steps.ops[grouping?.[0] ?? -1]?.group)}
        taken={[]}
        action={t({ message: "Group", context: "verb" })}
        onSubmit={(name) => grouping && steps.set(grouping, { group: name })}
      />
    </div>
  );
}
