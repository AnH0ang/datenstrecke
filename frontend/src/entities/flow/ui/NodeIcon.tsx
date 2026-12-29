import { t } from "@lingui/core/macro";
import { cn } from "cn";
import {
  AppWindowIcon,
  ArrowDownUpIcon,
  BlendIcon,
  BrainCircuitIcon,
  BrainCogIcon,
  CalendarRangeIcon,
  ChartScatterIcon,
  ChartSplineIcon,
  ClockIcon,
  CodeIcon,
  CopyIcon,
  CopyMinusIcon,
  DiffIcon,
  DicesIcon,
  FunctionSquareIcon,
  FunnelIcon,
  GaugeIcon,
  Grid3x3Icon,
  GroupIcon,
  ListOrderedIcon,
  ListPlusIcon,
  ListStartIcon,
  type LucideIcon,
  MapIcon,
  MapPinIcon,
  RadarIcon,
  RotateCcwSquareIcon,
  Rows3Icon,
  ShapesIcon,
  SparklesIcon,
  SpellCheckIcon,
  SplitIcon,
  Table2Icon,
  TrendingUpIcon,
  TrophyIcon,
  WorkflowIcon,
} from "lucide-react";

import { pluginOf } from "../model/plugins";
import type { Kind } from "../model/ports";

/** Transform types and the kinds of datasets share one table: a name is one or the other. */
const ICONS: Record<string, LucideIcon> = {
  query: WorkflowIcon,
  sql: CodeIcon,
  python: FunctionSquareIcon,
  split: SplitIcon,
  train: BrainCircuitIcon,
  train_auto: TrophyIcon,
  train_python: BrainCogIcon,
  train_clusters: ChartScatterIcon,
  train_anomalies: RadarIcon,
  train_forecast: ChartSplineIcon,
  predict: SparklesIcon,
  forecast: TrendingUpIcon,
  evaluate: GaugeIcon,
  sync: CopyIcon,
  filter: FunnelIcon,
  sort: ArrowDownUpIcon,
  top: ListOrderedIcon,
  limit: ListStartIcon,
  sample: DicesIcon,
  unique: CopyMinusIcon,
  group_by: GroupIcon,
  window: AppWindowIcon,
  pivot: Grid3x3Icon,
  unpivot: Rows3Icon,
  transpose: RotateCcwSquareIcon,
  join: BlendIcon,
  join_asof: ClockIcon,
  join_fuzzy: SpellCheckIcon,
  join_near: MapPinIcon,
  join_area: MapIcon,
  concat: ListPlusIcon,
  compare_rows: DiffIcon,
  resample: CalendarRangeIcon,
  table: Table2Icon,
  model: BrainCircuitIcon,
  evaluation: GaugeIcon,
};

const LABELS: Record<string, string> = {
  query: t`Transform with steps`,
  sql: t`Transform with SQL`,
  python: t`Transform with Python`,
  split: t`Divide rows into parts`,
  train: t`Fit a model`,
  train_auto: t`Compare algorithms and fit the best`,
  train_python: t`Fit a model with your own Python code`,
  train_clusters: t`Find groups of similar rows`,
  train_anomalies: t`Learn what is usual, to find odd rows`,
  train_forecast: t`Learn how numbers go on over time`,
  predict: t`Score rows with a model`,
  forecast: t`Say how each series goes on`,
  evaluate: t`Measure a model`,
  sync: t`Copy to another place`,
  filter: t`Keep the rows that meet a condition`,
  sort: t`Order the rows`,
  top: t`Keep the first rows of each group`,
  limit: t`Keep the first rows`,
  sample: t`Keep some rows at random`,
  unique: t`Keep one row per key`,
  group_by: t`One row per group, with totals`,
  window: t`Ranks, earlier rows and moving values`,
  pivot: t`Turn values into columns`,
  unpivot: t`Turn columns into rows`,
  transpose: t`Swap rows and columns`,
  join: t`Join another table by its keys`,
  join_asof: t`Join the nearest row in time`,
  join_fuzzy: t`Join texts that are written alike`,
  join_near: t`Join places that are close`,
  join_area: t`Find the area around a place`,
  concat: t`Append the rows of other tables`,
  compare_rows: t`Keep the rows that another table has too, or lacks`,
  resample: t`One row for each hour, day or month`,
  table: t`Rows`,
  model: t`A fitted model`,
  evaluation: t`Metrics of a model`,
};

/** A dataset carries the colour of its kind. A transform is neutral, so that the data stands out. */
const COLORS: Record<string, string> = {
  table: "var(--pop-lime)",
  model: "var(--pop-pink)",
  evaluation: "var(--pop-orange)",
};

export const KINDS: Kind[] = ["table", "model", "evaluation"];
export const nodeColor = (type: string) => COLORS[type] ?? "var(--secondary-background)";
/** What a type does. A plugin says it in the description of its class. */
export const nodeLabel = (type: string) => LABELS[type] ?? (pluginOf(type)?.about || type);

export function NodeIcon({ type, className = "size-4" }: { type: string; className?: string }) {
  const Icon = ICONS[type] ?? ShapesIcon;
  return <Icon className={className} aria-hidden />;
}

/** The icon on the colour of a kind, or on the neutral ground of a transform, which is round like its node. */
export const NodeTile = ({ type, className }: { type: string; className?: string }) => (
  <span
    className={cn(
      "on-bright inline-flex size-7 shrink-0 items-center justify-center border border-border",
      type in COLORS ? "rounded-sm" : "rounded-full",
      className,
    )}
    style={{ background: nodeColor(type) }}
  >
    <NodeIcon type={type} className="size-4 text-foreground" />
  </span>
);
