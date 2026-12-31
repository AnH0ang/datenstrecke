import { keepPreviousData, useQuery } from "@tanstack/react-query";

import { useMemo } from "react";

import { useEnvironment } from "@/entities/environment";
import { type ReportItem, reportRead } from "@/entities/report";
import { fileGetOptions, reportGet, type ReportGetOutput, reportListOptions } from "@/shared/api";

import type { Choice } from "./search";

export type Answer = ReportGetOutput["items"][number];

export type FilterAnswer = ReportGetOutput["filters"][number];

/** What an item says apart from some of its fields. */
const without = (item: ReportItem, fields: string[]) =>
  JSON.stringify(Object.entries(item).filter(([name, value]) => value !== undefined && !fields.includes(name)));
/** None of these changes a number. */
const LOOKS = ["title", "hide_title", "note", "width", "place", "colors", "references", "share", "log"];
/** What an item asks the server, as a text. Two items with the same one have the same numbers. */
export const asked = (item: ReportItem) => without(item, LOOKS);
/** Which rows a table asks for, whatever it says about them. */
const askedRows = (item: ReportItem) => without(item, [...LOOKS, "shares", "totals", "subtotals"]);

/** How often a screen on the wall reads the numbers again. */
const AGAIN = 5 * 60_000;

/** A report of the branch: its file, and the numbers of the environment, as far as a reader wants to see them. */
export function useReport(name: string, choices: Choice[], full: boolean) {
  const { project, env, path, query, branch, isMain, allowed } = useEnvironment();
  const list = useQuery(reportListOptions({ path, query: { ref: branch } }));
  const found = list.data?.reports.find((report) => report.name === name);
  const file = useQuery({
    ...fileGetOptions({ path: { ...path, path: found?.file ?? "" }, query: { ref: branch } }),
    enabled: found !== undefined,
  });
  const content = file.data?.content;
  // The same items as long as the file is the same, because a list that is being sorted knows them by themselves.
  const report = useMemo(() => (content === undefined ? null : reportRead(content)), [content]);
  // The same rule as on the server: on a branch, everybody could open a report to all.
  const hidden = isMain && report?.viewers ? allowed("dataset:read") : allowed("dataset:preview");
  const numbers = useQuery({
    queryKey: ["report", project, env, name, file.data?.hash, choices],
    queryFn: async ({ signal }) => {
      const chosen = choices.length ? { choices: JSON.stringify(choices) } : {};
      const { data } = await reportGet({
        path: { project, report: name },
        query: { ...query, ...chosen },
        signal,
        throwOnError: true,
      });
      // With the items that they answer, so that numbers stay with their item when it moves.
      const answers = (report?.items ?? []).map((item, index) => [item, data.items[index]] as const);
      return {
        exact: new Map(answers.map(([item, answer]) => [asked(item), answer])),
        rows: new Map(answers.map(([item, answer]) => [askedRows(item), answer])),
        filters: data.filters,
      };
    },
    enabled: Boolean(report?.items.length) && !found?.problem && !hidden,
    placeholderData: (previous, before) =>
      before?.queryKey[2] === env && before.queryKey[3] === name ? keepPreviousData(previous) : undefined,
    staleTime: 60_000,
    refetchInterval: full ? AGAIN : false,
    retry: false,
  });
  return {
    list,
    found,
    file,
    report,
    hidden,
    numbers,
    /** The numbers of an item. */
    answerOf: (item: ReportItem): Answer | undefined => numbers.data?.exact.get(asked(item)),
    /** The rows of a table stay while its totals change, which only the server works out. */
    rowsOf: (item: ReportItem): Answer | undefined => numbers.data?.rows.get(askedRows(item)),
  };
}
