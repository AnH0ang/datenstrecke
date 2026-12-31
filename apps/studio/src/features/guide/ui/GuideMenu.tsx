import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { ListChecksIcon } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { Button } from "@datenstrecke/ui/components/button";
import { Popover, PopoverContent, PopoverTrigger } from "@datenstrecke/ui/components/popover";
import { SidebarMenuBadge, SidebarMenuButton, SidebarMenuItem, useSidebar } from "@datenstrecke/ui/components/sidebar";

import { guideHide } from "../model/store";
import { useProgress } from "../model/use-progress";
import { GuideList, GuideProgress } from "./GuideList";

/** The entry of the sidebar, for whoever has asked for the guide. */
export function GuideMenu() {
  const progress = useProgress();
  const { isMobile, setOpenMobile } = useSidebar();
  const [open, setOpen] = useState(false);
  if (!progress) return null;
  const close = () => {
    setOpen(false);
    setOpenMobile(false);
  };
  return (
    <SidebarMenuItem>
      <Popover open={open} onOpenChange={setOpen}>
        <PopoverTrigger asChild>
          <SidebarMenuButton tooltip={t`Getting started`}>
            <ListChecksIcon />
            <span>
              <Trans>Getting started</Trans>
            </span>
          </SidebarMenuButton>
        </PopoverTrigger>
        <SidebarMenuBadge>
          {progress.seen}/{progress.total}
        </SidebarMenuBadge>
        <PopoverContent
          side={isMobile ? "top" : "right"}
          align="end"
          collisionPadding={16}
          aria-label={t`Getting started`}
          className="w-80 max-w-[calc(100vw-2rem)] space-y-3"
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
    </SidebarMenuItem>
  );
}
