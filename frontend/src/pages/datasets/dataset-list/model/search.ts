import { t } from "@lingui/core/macro";
import { useNavigate, useSearch } from "@tanstack/react-router";
import { useEffect, useRef, useState } from "react";

import { type LabelSearch, labelSearchRead } from "@/entities/dataset";
import { useSettled } from "@/shared/lib/hooks/use-settled";

export const STATES = { stale: t`Stale`, failing: t`Failing checks` } as const;
export type State = keyof typeof STATES;

/** What the address of the list holds: which datasets to show. */
export type DatasetSearch = LabelSearch & { q?: string; state?: State };

export function datasetSearchRead(search: Record<string, unknown>): DatasetSearch {
  const found: DatasetSearch = labelSearchRead(search);
  // A text such as 2026 comes out of the address as a number.
  if ((typeof search.q === "string" && search.q) || typeof search.q === "number") found.q = String(search.q);
  if (search.state === "stale" || search.state === "failing") found.state = search.state;
  return found;
}

/** The filters of the list, which all stand in the address. */
export function useDatasetSearch() {
  const { q = "", state, owner, tag, trust } = useSearch({ from: "/_app/projects/$project/datasets/" });
  const navigate = useNavigate({ from: "/projects/$project/datasets/" });
  const set = (changes: { [K in keyof DatasetSearch]: DatasetSearch[K] | undefined }, replace = false) =>
    void navigate({
      search: (before) =>
        Object.fromEntries(Object.entries({ ...before, ...changes }).filter(([, value]) => value)) as DatasetSearch,
      replace,
    });
  // The address follows a moment after the last letter, so that fast typing loses none.
  const [text, setText] = useState(q);
  const written = useRef(q);
  const settled = useSettled(text, 300);
  useEffect(() => {
    if (settled === written.current) return;
    written.current = settled;
    set({ q: settled }, true);
    // oxlint-disable-next-line react/exhaustive-deps
  }, [settled]);
  useEffect(() => {
    // The way back, or a link to the whole list.
    if (q === written.current) return;
    written.current = q;
    setText(q);
  }, [q]);
  const labels: LabelSearch = { ...(owner ? { owner } : {}), ...(tag ? { tag } : {}), ...(trust ? { trust } : {}) };
  return { text, setText, state, labels, set };
}
