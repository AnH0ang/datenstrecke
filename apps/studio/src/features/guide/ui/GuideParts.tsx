import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { type ReactNode, useState } from "react";
import { toast } from "sonner";

import { Button } from "@datenstrecke/ui/components/button";
import { Popover, PopoverContent, PopoverTrigger } from "@datenstrecke/ui/components/popover";

import { focusStay } from "../model/focus";
import { guideHide } from "../model/store";
import type { Progress } from "../model/use-progress";
import { GuideList, GuideProgress } from "./GuideList";

type Props = { progress: Progress; side: "top" | "right"; children: ReactNode; onClose?: () => void };

/** All parts of the guide, to jump to any of them. `children` is the button that opens the list. */
export function GuideParts({ progress, side, children, onClose }: Props) {
  const [open, setOpen] = useState(false);
  const close = () => {
    setOpen(false);
    onClose?.();
  };
  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>{children}</PopoverTrigger>
      <PopoverContent
        side={side}
        align={side === "top" ? "start" : "end"}
        collisionPadding={16}
        aria-label={t`Getting started`}
        className="w-80 max-w-[calc(100vw-2rem)] space-y-3"
        onCloseAutoFocus={focusStay}
      >
        <div className="flex items-center justify-between">
          <span className="font-bold">
            <Trans>Getting started</Trans>
          </span>
          <Button
            size="xs"
            variant="ghost"
            onClick={() => {
              close();
              guideHide();
              toast.info(t`The guide is hidden`, { description: t`Help brings it back, with what you have done.` });
            }}
          >
            <Trans>Hide</Trans>
          </Button>
        </div>
        <GuideProgress {...progress} />
        <GuideList progress={progress} onPick={close} />
      </PopoverContent>
    </Popover>
  );
}
