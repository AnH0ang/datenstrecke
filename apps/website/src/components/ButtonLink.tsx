import { Button } from "@datenstrecke/ui/components/button";
import type { ComponentProps } from "react";

type Props = ComponentProps<"a"> & { variant?: "default" | "outline"; large?: boolean };

/** A link that looks like a button. */
export function ButtonLink({ variant, large = false, children, ...props }: Props) {
  return (
    <Button asChild variant={variant} className={large ? "h-12 px-6 text-base font-bold" : ""}>
      <a {...props}>{children}</a>
    </Button>
  );
}
