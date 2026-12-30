import { useQueries, useQuery } from "@tanstack/react-query";
import { useMemo } from "react";

import { useEnvironment } from "@/entities/environment";
import type { Loss, Place, Reader } from "@/entities/flow";
import { isReport, itemsUsing, reportRead } from "@/entities/report";
import { type ChangeGetOutput, fileGetOptions, reportListOptions } from "@/shared/api";

type Files = Record<string, string>;
/** A report that shows something of what a branch takes away, and what is left of that on the branch. */
export type ReportUse = { name: string; title: string; places: Place[]; now: Reader["now"] };

/** The reports that use a lost column, or one of the columns that go with it. */
export function reportsUsing(loss: Loss, before: Files, after: Files): ReportUse[] {
  const spots = loss.whole ? [loss] : [loss, ...loss.along];
  const placesIn = (text: string) => {
    const items = reportRead(text)?.items ?? [];
    return spots.flatMap((spot) => itemsUsing(items, spot.dataset, spot.column));
  };
  return Object.entries(before).flatMap(([path, text]) => {
    const places = placesIn(text);
    if (!places.length) return [];
    const later = after[path];
    const now = later === undefined ? "gone" : placesIn(later).length ? "reads" : "changed";
    const name = path.replace(/^reports\/|\.ya?ml$/g, "");
    return [{ name, title: reportRead(text)?.title || name, places, now }];
  });
}

export type Sent = { title: string; to: string[] };

/** The reports that a branch sends to somebody who does not get them today. */
export const reportsSent = (files: Pick<ChangeGetOutput["files"][number], "path" | "before" | "after">[]): Sent[] =>
  files
    .filter((file) => isReport(file.path))
    .flatMap((file) => {
      const [before, after] = [reportRead(file.before ?? ""), reportRead(file.after ?? "")];
      const to = after?.send_to.filter((name) => !before?.send_to.includes(name)) ?? [];
      return to.length ? [{ title: after?.title || file.path, to }] : [];
    });

/** The files of the reports on `main` and on the branch. Without something that goes away, nobody asks for them. */
export function useReportFiles(change: ChangeGetOutput, wanted: boolean): { before: Files; after: Files } {
  const { path, branch } = useEnvironment();
  const { data } = useQuery({ ...reportListOptions({ path, query: { ref: branch } }), enabled: wanted });
  const after = useQueries({
    queries: (data?.reports ?? []).map(({ file }) =>
      fileGetOptions({ path: { ...path, path: file }, query: { ref: branch } }),
    ),
    combine: (found) =>
      Object.fromEntries(found.flatMap(({ data: file }) => (file ? [[file.path, file.content]] : []))) as Files,
  });
  return useMemo(() => {
    const before = { ...after };
    for (const file of change.files.filter((item) => isReport(item.path))) {
      if (file.before === null) delete before[file.path];
      else before[file.path] = file.before;
    }
    return { before, after };
  }, [after, change.files]);
}
