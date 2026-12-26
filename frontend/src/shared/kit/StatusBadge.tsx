import { cn } from "cn";
import type { ReactNode } from "react";

import { Badge } from "@/shared/ui/badge";

export type Tone = "success" | "warning" | "info" | "destructive" | "neutral";

const DOTS: Record<Tone, string> = {
  success: "bg-success",
  warning: "bg-warning",
  info: "bg-info",
  destructive: "bg-destructive",
  neutral: "bg-muted-foreground/50",
};

export const StatusDot = ({ tone, className }: { tone: Tone; className?: string }) => (
  <span className={cn("inline-block size-2 shrink-0 rounded-full", DOTS[tone], className)} aria-hidden />
);

/** A status always has a word beside its colour. */
export function StatusBadge({ tone, children, className }: { tone: Tone; children: ReactNode; className?: string }) {
  return (
    <Badge variant="outline" className={cn("gap-1.5 font-sans font-normal", className)}>
      <StatusDot tone={tone} />
      {children}
    </Badge>
  );
}
