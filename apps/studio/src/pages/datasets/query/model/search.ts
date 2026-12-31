import { type ChartSpec, specRead } from "@/widgets/chart-builder";

/** What to start with, as other pages link to it: a dataset, or a query with its chart. */
export type QuerySearch = { dataset?: string; query?: string; chart?: ChartSpec };

declare module "@tanstack/react-router" {
  interface HistoryState {
    /** A click in the Studio asks for the result as well. An address from elsewhere never runs a query by itself. */
    run?: boolean;
  }
}

export function querySearchRead(search: Record<string, unknown>): QuerySearch {
  const found: QuerySearch = {};
  if (typeof search.dataset === "string") found.dataset = search.dataset;
  if (typeof search.query === "string") found.query = search.query;
  const chart = specRead(search.chart);
  if (chart) found.chart = chart;
  return found;
}
