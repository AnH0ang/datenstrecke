import type { ComponentProps, ReactNode } from "react";

import { Form } from "@/shared/form";
import { ActionButton } from "@/shared/kit";
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@datenstrecke/ui/components/card";

type Props = {
  title: string;
  description?: ReactNode;
  /** Where the setting is stored and when it takes effect. */
  note?: ReactNode;
  action?: string;
  blocked?: string | undefined;
  disabled?: boolean;
  destructive?: boolean;
  /** What the action submits. */
  form?: ComponentProps<typeof Form>["form"];
  children?: ReactNode;
};

/** One setting: what it is, the control, and a footer that says where it is stored. */
export function Section({ title, description, note, action, blocked, disabled, destructive, form, children }: Props) {
  const card = (
    <Card className={`gap-4 overflow-hidden pt-5 pb-0 ${destructive ? "shadow-[4px_4px_0_0_var(--destructive)]" : ""}`}>
      <CardHeader className="px-5">
        <CardTitle>{title}</CardTitle>
        {description && <CardDescription>{description}</CardDescription>}
      </CardHeader>
      {children && <CardContent className="px-5">{children}</CardContent>}
      {(note || action) && (
        <CardFooter className="min-h-14 justify-between gap-4 border-t bg-muted px-5 py-3 text-sm text-muted-foreground [.border-t]:pt-3">
          <span className="min-w-0">{note}</span>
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
  );
  return form ? <Form form={form}>{card}</Form> : card;
}
