import { type Filter, filtersRead } from "@/entities/dataset";
import { type ChartSpec, specRead } from "@/widgets/chart-builder";

const TABS = ["overview", "data", "charts", "correlations", "checks", "history", "lineage"] as const;
export type Tab = (typeof TABS)[number];

/** What somebody looks at is a part of the address, so that it can be shared and survives a reload. */
export type DatasetSearch = {
  tab?: Tab;
  filters?: Filter[];
  chart?: ChartSpec;
  target?: string;
  /** The fingerprint of an older snapshot, in the place of the current one. */
  snapshot?: string;
  /** The column that the lineage follows. */
  column?: string;
};

export function datasetSearchRead(search: Record<string, unknown>): DatasetSearch {
  const found: DatasetSearch = {};
  const tab = TABS.find((item) => item === search.tab);
  if (tab) found.tab = tab;
  const filters = filtersRead(search.filters);
  if (filters.length) found.filters = filters;
  const chart = specRead(search.chart);
  if (chart) found.chart = chart;
  for (const name of ["target", "snapshot", "column"] as const) {
    const value = search[name];
    if (typeof value === "string" && value) found[name] = value;
  }
  return found;
}
