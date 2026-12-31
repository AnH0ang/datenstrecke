import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { ListChecksIcon } from "lucide-react";

import { SidebarMenuBadge, SidebarMenuButton, SidebarMenuItem, useSidebar } from "@datenstrecke/ui/components/sidebar";

import { useProgress } from "../model/use-progress";
import { GuideParts } from "./GuideParts";

/** The entry of the sidebar, for whoever has asked for the guide. */
export function GuideMenu() {
  const progress = useProgress();
  const { isMobile, setOpenMobile } = useSidebar();
  if (!progress) return null;
  return (
    <SidebarMenuItem>
      <GuideParts progress={progress} side={isMobile ? "top" : "right"} onClose={() => setOpenMobile(false)}>
        <SidebarMenuButton tooltip={t`Getting started`}>
          <ListChecksIcon />
          <span>
            <Trans>Getting started</Trans>
          </span>
        </SidebarMenuButton>
      </GuideParts>
      <SidebarMenuBadge>
        {progress.seen}/{progress.total}
      </SidebarMenuBadge>
    </SidebarMenuItem>
  );
}
