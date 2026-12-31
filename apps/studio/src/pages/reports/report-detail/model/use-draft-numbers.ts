import { useQuery, useQueryClient } from "@tanstack/react-query";

import { useEnvironment } from "@/entities/environment";
import type { ReportItem } from "@/entities/report";
import { reportDraft } from "@/shared/api";
import { useSettled } from "@/shared/lib/hooks/use-settled";

import { type Answer, asked } from "./use-report";

/** The numbers that any part of the editor has asked for, such as the dialog in which a tile was made. */
export function useKnownNumbers() {
  const { project, env } = useEnvironment();
  const client = useQueryClient();
  const keyOf = (item: ReportItem) => ["report-item", project, env, asked(item)];
  return {
    knownOf: (item: ReportItem) => client.getQueryData<Answer>(keyOf(item)),
    keep: (item: ReportItem, answer: Answer) => void client.setQueryData(keyOf(item), answer),
  };
}

/**
 * The numbers of items that are not saved yet. Only what nobody has asked before goes to the server, once nobody has
 * typed for a moment. While the saved numbers are on their way, `wait` keeps it from asking for the same ones.
 */
export function useDraftNumbers(
  items: ReportItem[],
  savedOf: (item: ReportItem) => Answer | undefined = () => undefined,
  wait = false,
) {
  const { project, env, path, query, allowed } = useEnvironment();
  const { knownOf, keep } = useKnownNumbers();
  const answerOf = (item: ReportItem) => savedOf(item) ?? knownOf(item);
  const open = items.filter((item) => item.type !== "text" && !answerOf(item));
  // As a text, because the same items are other objects after every letter.
  const wanted = useSettled(JSON.stringify([...new Map(open.map((item) => [asked(item), item])).values()]), 400);
  const { error } = useQuery({
    queryKey: ["report-draft", project, env, wanted],
    queryFn: async ({ signal }) => {
      const drafts = JSON.parse(wanted) as ReportItem[];
      const { data } = await reportDraft({ path, query, body: { items: drafts }, signal, throwOnError: true });
      drafts.forEach((item, index) => {
        const answer = data.items[index];
        if (answer) keep(item, { ...answer, unfiltered: [] });
      });
      return drafts.length;
    },
    enabled: wanted !== "[]" && !wait && !allowed("dataset:preview"),
    retry: false,
    // The answers are not in what this query gives, so its end alone has to draw the page again.
    notifyOnChangeProps: "all",
  });
  return { answerOf, error, pending: open.length > 0 && !error };
}
