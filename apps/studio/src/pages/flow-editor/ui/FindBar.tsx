import { plural, t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { ChevronDownIcon, ChevronUpIcon, XIcon } from "lucide-react";
import type { Ref } from "react";

import { IconButton } from "@/shared/kit";
import { Button } from "@datenstrecke/ui/components/button";
import { Separator } from "@datenstrecke/ui/components/separator";
import { ToggleGroup, ToggleGroupItem } from "@datenstrecke/ui/components/toggle-group";

import { type Filter, FILTERS, type Found, type Wanted } from "../model/find";
import { FindField } from "./FindField";

type Props = {
  wanted: Wanted;
  found: Found | undefined;
  /** How many stops each filter has. */
  counts: Record<Filter, number>;
  /** The stop that the canvas shows. -1 before the first one. */
  at: number;
  fieldRef: Ref<HTMLInputElement>;
  onText: (text: string) => void;
  onFilters: (filters: Filter[]) => void;
  /** To the next stop, or with -1 to the one before. */
  onStep: (by: 1 | -1) => void;
  onEverywhere: () => void;
  onClose: () => void;
};

/** Narrows a search down by state, says how much it found, and steps through it. It stands above the toolbar. */
export function FindBar({ wanted, found, counts, at, ...props }: Props) {
  const hits = found?.hits ?? [];
  const hit = hits[at];
  return (
    <div
      className="flex max-w-full flex-wrap items-center justify-center gap-2 rounded-xl border bg-popover p-2 shadow-md"
      role="search"
      aria-label={t`Find on the canvas`}
    >
      {/* A wider canvas has the field in the toolbar. */}
      <div className="@3xl:hidden">
        <FindField
          fieldRef={props.fieldRef}
          text={wanted.text}
          onText={props.onText}
          onStep={props.onStep}
          onClose={props.onClose}
        />
      </div>
      <ToggleGroup
        type="multiple"
        variant="outline"
        size="sm"
        spacing={1}
        className="flex-wrap justify-center"
        value={wanted.filters}
        onValueChange={(next: string[]) => props.onFilters(next as Filter[])}
        aria-label={t`Only nodes that are`}
      >
        {(Object.keys(FILTERS) as Filter[]).map((filter) => (
          <ToggleGroupItem
            key={filter}
            value={filter}
            // One that is on can always be turned off, also when nothing is left of it.
            disabled={!counts[filter] && !wanted.filters.includes(filter)}
          >
            {FILTERS[filter]} <span className="tabular-nums opacity-70">{counts[filter]}</span>
          </ToggleGroupItem>
        ))}
      </ToggleGroup>
      <Separator orientation="vertical" className="mx-0.5 hidden h-5! @3xl:block" />
      <span className="flex items-center gap-1">
        <span className="min-w-24 text-center text-sm" aria-live="polite">
          {!found ? (
            <span className="text-muted-foreground">
              <Trans>Type or choose</Trans>
            </span>
          ) : hit ? (
            <span title={hit.where ? t`${hit.node}, in ${hit.where}` : hit.node}>
              <span className="tabular-nums">
                <Trans>
                  {at + 1} of {hits.length}
                </Trans>
              </span>
              {hit.where && (
                <span className="ml-1.5 inline-block max-w-48 truncate align-bottom text-muted-foreground">
                  <Trans>in {hit.where}</Trans>
                </span>
              )}
            </span>
          ) : hits.length ? (
            plural(hits.length, { one: "# hit", other: "# hits" })
          ) : (
            t`Nothing found`
          )}
        </span>
        <IconButton label={t`The one before (Shift+Enter)`} disabled={!hits.length} onClick={() => props.onStep(-1)}>
          <ChevronUpIcon />
        </IconButton>
        <IconButton label={t`The next one (Enter)`} disabled={!hits.length} onClick={() => props.onStep(1)}>
          <ChevronDownIcon />
        </IconButton>
        {found && found.elsewhere > 0 && (
          <Button size="xs" variant="outline" onClick={props.onEverywhere}>
            <Trans>{found.elsewhere} more in other flows</Trans>
          </Button>
        )}
        <IconButton label={t`Close the search`} onClick={props.onClose}>
          <XIcon />
        </IconButton>
      </span>
    </div>
  );
}
