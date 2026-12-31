import { cn } from "cn";
import type { CSSProperties, ReactNode } from "react";

import { type Place, placesOf, type ReportItem } from "@/entities/report";

import type { RowsOf } from "../model/draft";

type Props = { items: ReportItem[]; rowsOf: RowsOf; children: (item: ReportItem) => ReactNode };

/**
 * The page as people read it. Where it is wide enough, every item has its place. A narrower page and a phone show them
 * below each other in the order of the file, and only two key figures fit beside each other there.
 */
export function ReportGrid({ items, rowsOf, children }: Props) {
  const places = placesOf(items, rowsOf);
  return (
    <div className="@container min-w-0">
      {/* A row grows with a text that is longer than its place, so that nobody has to scroll in it. */}
      <div data-guide="report" className="grid grid-cols-12 gap-4 @2xl:auto-rows-[minmax(24px,auto)]">
        {items.map((item, index) => {
          const place = places[index] as Place;
          return (
            <div
              // Items have no names, and two of them can be the same.
              key={`${index} ${item.type}`}
              className={cn(
                "min-w-0 @2xl:col-(--column) @2xl:row-(--row) print:break-inside-avoid",
                item.kind === "figure" ? "col-span-6" : "col-span-12",
              )}
              style={
                {
                  "--column": `${place.x + 1} / span ${place.width}`,
                  "--row": `${place.y + 1} / span ${place.height}`,
                } as CSSProperties
              }
            >
              {children(item)}
            </div>
          );
        })}
      </div>
    </div>
  );
}
