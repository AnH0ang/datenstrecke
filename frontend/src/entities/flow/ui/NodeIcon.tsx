import { cn } from "cn";
import {
  BrainCircuitIcon,
  BrainCogIcon,
  CodeIcon,
  CopyIcon,
  FunctionSquareIcon,
  GaugeIcon,
  type LucideIcon,
  ShapesIcon,
  SparklesIcon,
  SplitIcon,
  Table2Icon,
  TrophyIcon,
  WorkflowIcon,
} from "lucide-react";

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
  predict: SparklesIcon,
  evaluate: GaugeIcon,
  sync: CopyIcon,
  table: Table2Icon,
  model: BrainCircuitIcon,
  evaluation: GaugeIcon,
};

const LABELS: Record<string, string> = {
  query: "Transform with steps",
  sql: "Transform with SQL",
  python: "Transform with Python",
  split: "Divide rows into parts",
  train: "Fit a model",
  train_auto: "Compare algorithms and fit the best",
  train_python: "Fit a model with your own Python code",
  predict: "Score rows with a model",
  evaluate: "Measure a model",
  sync: "Copy to another place",
  table: "Rows",
  model: "A fitted model",
  evaluation: "Metrics of a model",
};

/** A dataset carries the colour of its kind. A transform is neutral, so that the data stands out. */
const COLORS: Record<string, string> = {
  table: "var(--pop-lime)",
  model: "var(--pop-pink)",
  evaluation: "var(--pop-orange)",
};

export const KINDS: Kind[] = ["table", "model", "evaluation"];
export const nodeColor = (type: string) => COLORS[type] ?? "var(--secondary-background)";
export const nodeLabel = (type: string) => LABELS[type] ?? type;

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
