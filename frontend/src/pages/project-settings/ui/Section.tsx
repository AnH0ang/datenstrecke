import type { FormEvent, ReactNode } from "react";

import { ActionButton } from "@/shared/kit";
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/shared/ui/card";

type Props = {
  title: string;
  description?: ReactNode;
  /** Where the setting is stored and when it takes effect. */
  note?: ReactNode;
  action?: string;
  blocked?: string | undefined;
  disabled?: boolean;
  destructive?: boolean;
  onSubmit?: () => void;
  children?: ReactNode;
};

/** One setting: what it is, the control, and a footer that says where it is stored. */
export function Section({
  title,
  description,
  note,
  action,
  blocked,
  disabled,
  destructive,
  onSubmit,
  children,
}: Props) {
  const submit = (event: FormEvent) => {
    event.preventDefault();
    onSubmit?.();
  };
  return (
    <form onSubmit={submit}>
      <Card
        className={`gap-5 overflow-hidden pt-5 pb-0 ${destructive ? "shadow-[5px_5px_0_0_var(--destructive)]" : ""}`}
      >
        <CardHeader className="px-5">
          <CardTitle>{title}</CardTitle>
          {description && <CardDescription>{description}</CardDescription>}
        </CardHeader>
        {children && <CardContent className="px-5">{children}</CardContent>}
        {(note || action) && (
          <CardFooter className="min-h-14 justify-between gap-4 border-t bg-muted px-5 py-3 text-sm text-muted-foreground [.border-t]:pt-3">
            <span>{note}</span>
            {action && (
              <ActionButton
                type="submit"
                size="sm"
                variant={destructive ? "destructive" : "default"}
                blocked={blocked}
                disabled={disabled}
              >
                {action}
              </ActionButton>
            )}
          </CardFooter>
        )}
      </Card>
    </form>
  );
}
