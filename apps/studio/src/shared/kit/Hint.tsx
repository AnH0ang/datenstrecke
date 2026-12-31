import type { ComponentProps, ReactNode } from "react";

import { Button } from "@datenstrecke/ui/components/button";
import { Tooltip, TooltipContent, TooltipTrigger } from "@datenstrecke/ui/components/tooltip";

export const Hint = ({
  text,
  children,
  side,
}: {
  text: ReactNode;
  children: ReactNode;
  side?: "top" | "right" | "bottom" | "left";
}) => (
  <Tooltip>
    <TooltipTrigger asChild>{children}</TooltipTrigger>
    <TooltipContent {...(side ? { side } : {})}>{text}</TooltipContent>
  </Tooltip>
);

/** A button that stays visible when it may not be used, and says why. */
export function ActionButton({ blocked, ...props }: ComponentProps<typeof Button> & { blocked?: string | undefined }) {
  if (!blocked) return <Button {...props} />;
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <span className="inline-flex" tabIndex={0}>
          <Button {...props} disabled className={props.className} />
        </span>
      </TooltipTrigger>
      <TooltipContent>{blocked}</TooltipContent>
    </Tooltip>
  );
}

/** An icon-only button has a tooltip and a label. */
export function IconButton({
  label,
  blocked,
  ...props
}: ComponentProps<typeof Button> & { label: string; blocked?: string | undefined }) {
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <span className="inline-flex">
          <Button
            size="icon-sm"
            variant="ghost"
            aria-label={label}
            {...props}
            disabled={props.disabled || Boolean(blocked)}
          />
        </span>
      </TooltipTrigger>
      <TooltipContent>{blocked ?? label}</TooltipContent>
    </Tooltip>
  );
}
