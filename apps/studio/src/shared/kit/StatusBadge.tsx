import { cn } from "cn";
import type { ReactNode } from "react";

import { Badge } from "@datenstrecke/ui/components/badge";

export type Tone = "success" | "warning" | "info" | "destructive" | "neutral";

const FILLS: Record<Tone, string> = {
  success: "bg-success text-main-foreground",
  warning: "bg-warning text-main-foreground",
  info: "bg-info text-main-foreground",
  destructive: "bg-destructive text-main-foreground",
  neutral: "bg-secondary-background text-foreground",
};

export const StatusDot = ({ tone, className }: { tone: Tone; className?: string }) => (
  <span
    className={cn("inline-block size-2.5 shrink-0 rounded-full border-[1.5px] border-border", FILLS[tone], className)}
    aria-hidden
  />
);

/** A status always has a word beside its colour. */
export function StatusBadge({ tone, children, className }: { tone: Tone; children: ReactNode; className?: string }) {
  return (
    <Badge variant="outline" className={cn(FILLS[tone], className)}>
      {children}
    </Badge>
  );
}
