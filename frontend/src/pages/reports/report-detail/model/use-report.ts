import { keepPreviousData, useQuery } from "@tanstack/react-query";

import { useMemo } from "react";

import { useEnvironment } from "@/entities/environment";
import { type ReportItem, reportRead } from "@/entities/report";
import { fileGetOptions, reportGet, type ReportGetOutput, reportListOptions } from "@/shared/api";

export type Answer = ReportGetOutput["items"][number];

/** What an item asks of the data. Its title and its place on the page change none of its numbers. */
const asked = (item: ReportItem) => JSON.stringify({ ...item, title: "", width: "" });

/** A report of the branch: its file, and the numbers of the environment. */
export function useReport(name: string) {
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
    queryKey: ["report", project, env, name, file.data?.hash],
    queryFn: async ({ signal }) => {
      const { data } = await reportGet({ path: { project, report: name }, query, signal, throwOnError: true });
      // With the items that they answer, so that numbers stay with their item when it moves.
      return new Map((report?.items ?? []).map((item, index) => [asked(item), data.items[index]]));
    },
    enabled: Boolean(report?.items.length) && !found?.problem && !hidden,
    placeholderData: (previous, before) =>
      before?.queryKey[2] === env && before.queryKey[3] === name ? keepPreviousData(previous) : undefined,
    staleTime: 60_000,
    retry: false,
  });
  return {
    list,
    found,
    file,
    report,
    hidden,
    numbers,
    answerOf: (item: ReportItem): Answer | undefined => numbers.data?.get(asked(item)),
  };
}
