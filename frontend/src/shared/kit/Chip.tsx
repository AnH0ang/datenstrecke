import { cn } from "cn";
import type { ComponentProps } from "react";

import { Badge } from "@/shared/ui/badge";

/** A name in a row of names, such as a column or a scope. Badges have no shape of their own, so names would run together. */
export const Chip = ({ className, ...props }: ComponentProps<typeof Badge>) => (
  <Badge
    variant="secondary"
    className={cn(
      "gap-1 bg-secondary px-1.5 py-0.5 font-mono text-xs font-normal text-secondary-foreground",
      className,
    )}
    {...props}
  />
);
