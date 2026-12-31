import { t } from "@lingui/core/macro";
import { cn } from "cn";
import { SearchIcon } from "lucide-react";
import type { Ref } from "react";

import { Input } from "@datenstrecke/ui/components/input";

type Props = {
  fieldRef: Ref<HTMLInputElement>;
  text: string;
  className?: string;
  onText: (text: string) => void;
  onFocus?: () => void;
  onStep: (by: 1 | -1) => void;
  onClose: () => void;
};

/** What to search for on the canvas. Enter goes to the next hit, and Escape ends the search. */
export const FindField = ({ fieldRef, text, className, onText, onFocus, onStep, onClose }: Props) => (
  <div className={cn("relative w-52", className)}>
    <SearchIcon className="absolute top-2 left-2 size-4 text-muted-foreground" />
    <Input
      ref={fieldRef}
      value={text}
      onChange={(event) => onText(event.target.value)}
      onFocus={onFocus}
      onKeyDown={(event) => {
        if (event.key === "Enter") {
          event.preventDefault();
          onStep(event.shiftKey ? -1 : 1);
        }
        if (event.key !== "Escape") return;
        onClose();
        event.currentTarget.blur();
      }}
      placeholder={t`Name, column or code`}
      aria-label={t`Search on the canvas`}
      className="h-8 pl-8 text-ellipsis"
    />
  </div>
);
