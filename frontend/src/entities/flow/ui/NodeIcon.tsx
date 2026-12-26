import { cn } from "cn";
import {
  BrainCircuitIcon,
  CodeIcon,
  DatabaseIcon,
  FileOutputIcon,
  FunctionSquareIcon,
  GaugeIcon,
  type LucideIcon,
  ShapesIcon,
  SparklesIcon,
  SplitIcon,
  WorkflowIcon,
} from "lucide-react";

const ICONS: Record<string, LucideIcon> = {
  source: DatabaseIcon,
  query: WorkflowIcon,
  sql: CodeIcon,
  python: FunctionSquareIcon,
  split: SplitIcon,
  train: BrainCircuitIcon,
  predict: SparklesIcon,
  evaluate: GaugeIcon,
  sink: FileOutputIcon,
};

const LABELS: Record<string, string> = {
  source: "Read files or a table",
  query: "Transform with steps",
  sql: "Transform with SQL",
  python: "Run a Python function",
  split: "Divide rows into parts",
  train: "Fit a model",
  predict: "Score rows with a model",
  evaluate: "Measure a model",
  sink: "Write to a connection",
};

/** The colour of a type says what it does in a flow: read, transform, learn or write. */
const COLORS: Record<string, string> = {
  source: "var(--pop-lime)",
  query: "var(--pop-lilac)",
  sql: "var(--pop-lilac)",
  python: "var(--pop-lilac)",
  split: "var(--pop-lilac)",
  train: "var(--pop-pink)",
  predict: "var(--pop-pink)",
  evaluate: "var(--pop-pink)",
  sink: "var(--pop-orange)",
};

export const nodeColor = (type: string) => COLORS[type] ?? "var(--pop-indigo)";
export const nodeTypeLabel = (type: string) => LABELS[type] ?? type;

export function NodeIcon({ type, className = "size-4" }: { type: string; className?: string }) {
  const Icon = ICONS[type] ?? ShapesIcon;
  return <Icon className={className} aria-hidden />;
}

/** The icon on the colour of its type. */
export const NodeTile = ({ type, className }: { type: string; className?: string }) => (
  <span
    className={cn(
      "on-bright inline-flex size-7 shrink-0 items-center justify-center rounded-sm border border-border",
      className,
    )}
    style={{ background: nodeColor(type) }}
  >
    <NodeIcon type={type} className="size-4 text-foreground" />
  </span>
);
