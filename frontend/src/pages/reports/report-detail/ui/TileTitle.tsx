import { t } from "@lingui/core/macro";
import { cn } from "cn";

import type { ReportItem } from "@/entities/report";

/** Changes a tile. What is typed into one field one letter after the other has the same `about`. */
export type TileEdit = { selected: boolean; onChange: (change: Partial<ReportItem>, about: string) => void };

type Props = {
  item: ReportItem;
  /** What the tile is called as long as nobody gave it a title. */
  auto: string;
  edit: TileEdit | undefined;
  className?: string;
};

/** Looks like the text that it changes, so that a tile is as large while it is edited as it is for its readers. */
const FIELD =
  "-mx-1 w-[calc(100%+0.5rem)] min-w-0 truncate rounded-sm bg-transparent px-1 outline-none hover:bg-muted focus:bg-muted focus-visible:ring-2 focus-visible:ring-ring";

/** The heading of a tile and the sentence below it. Whoever edits the report types right into them. */
export function TileTitle({ item, auto, edit, className }: Props) {
  // A title that nobody sees, or that nobody has written yet, can still be found while its tile is chosen.
  const titled = edit?.selected || (!item.hide_title && auto !== "");
  const noted = item.note || edit?.selected;
  if (!titled && !noted) return null;
  if (!edit)
    return (
      <div className="min-w-0">
        {titled && (
          <h2 className={cn("truncate text-sm font-bold", className)} title={auto}>
            {auto}
          </h2>
        )}
        {item.note && <p className="text-xs text-muted-foreground">{item.note}</p>}
      </div>
    );
  return (
    <div className="min-w-0">
      {titled && (
        <input
          aria-label={t`Title`}
          className={cn(
            FIELD,
            "block text-sm font-bold placeholder:text-foreground/60",
            className,
            item.hide_title && "line-through opacity-60",
          )}
          value={item.title ?? ""}
          placeholder={auto || t`Add a title`}
          onChange={(event) => edit.onChange({ title: event.target.value }, "title")}
        />
      )}
      {noted && (
        <input
          aria-label={t`Note`}
          className={cn(FIELD, "block text-xs text-muted-foreground")}
          value={item.note ?? ""}
          placeholder={t`Add a note`}
          onChange={(event) => edit.onChange({ note: event.target.value }, "note")}
        />
      )}
    </div>
  );
}
