import { cn } from "cn";
import type { ReactNode } from "react";

import {
  Card,
  CardAction,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@datenstrecke/ui/components/card";

type Props = {
  title: ReactNode;
  hint?: ReactNode;
  action?: ReactNode;
  className?: string;
  children: ReactNode;
};

/** The frame of a plot or a table: what it shows, and how to read it in one line. */
export const Plot = ({ title, hint, action, className, children }: Props) => (
  <Card className={cn("min-w-0 gap-4 py-5", className)}>
    <CardHeader className="px-5">
      <CardTitle>{title}</CardTitle>
      {hint && <CardDescription>{hint}</CardDescription>}
      {action && <CardAction>{action}</CardAction>}
    </CardHeader>
    <CardContent className="min-w-0 px-5">{children}</CardContent>
  </Card>
);
