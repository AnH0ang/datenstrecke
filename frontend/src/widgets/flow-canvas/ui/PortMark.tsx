import { cn } from "cn";

type Props = {
  /** What goes through the port. Its shape says so: rows are round, a model is a diamond, metrics a square. */
  kind: string | null | undefined;
  /** It asks for a wire that it does not have. */
  open?: boolean;
  className?: string;
  color?: string | undefined;
};

/**
 * The visible part of a port. It is drawn inside of its handle, because React Flow takes the end of a wire from the
 * box of the handle: the box of a turned handle is larger, which would put the wire beside it.
 */
export const PortMark = ({ kind, open = false, className, color }: Props) => (
  <span
    className={cn(
      "pointer-events-none absolute inset-0 border-2",
      kind === "model" ? "rotate-45 rounded-[2px]" : kind === "evaluation" ? "rounded-[2px]" : "rounded-full",
      open ? "border-dashed border-destructive bg-card" : "border-border bg-secondary-background",
      className,
    )}
    style={{ background: color }}
  />
);
