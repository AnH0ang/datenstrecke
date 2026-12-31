import { Alert, AlertDescription, AlertTitle } from "@datenstrecke/ui/components/alert";
import { CircleAlertIcon, CircleCheckIcon, InfoIcon, type LucideIcon, TriangleAlertIcon } from "lucide-react";
import type { ReactNode } from "react";

const KINDS: Record<string, { icon: LucideIcon; color: string }> = {
  info: { icon: InfoIcon, color: "bg-info" },
  warning: { icon: TriangleAlertIcon, color: "bg-warning" },
  error: { icon: CircleAlertIcon, color: "bg-destructive" },
  success: { icon: CircleCheckIcon, color: "bg-success" },
};

/** A note or a warning between `:::note` and `:::`. */
export function Note({ type = "info", children }: { type?: string; children: ReactNode }) {
  const { icon: Icon, color } = KINDS[type] ?? { icon: InfoIcon, color: "bg-info" };
  return (
    <Alert role="note" className={`on-bright my-6 ${color}`}>
      <Icon aria-hidden />
      {children}
    </Alert>
  );
}

export const NoteTitle = ({ children }: { children: ReactNode }) => (
  <AlertTitle className="line-clamp-none">{children}</AlertTitle>
);

export const NoteText = ({ children }: { children: ReactNode }) => (
  <AlertDescription className="prose-no-margin block text-[0.9375rem] leading-relaxed text-foreground">
    {children}
  </AlertDescription>
);
