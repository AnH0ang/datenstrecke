import { buttonVariants } from "@datenstrecke/ui/components/button";
import { cn } from "cn";
import {
  Sidebar,
  SidebarCollapseTrigger,
  SidebarProvider,
  SidebarTrigger,
  useSidebar,
} from "fumadocs-ui/layouts/notebook/slots/sidebar";
import type { ComponentProps } from "react";

const BUTTON = buttonVariants({ variant: "ghost", size: "icon-sm" });

/** The navigation of Fumadocs, opened and closed with buttons that look like the others. */
export const sidebar = {
  provider: SidebarProvider,
  root: Sidebar,
  trigger: ({ className, ...props }: ComponentProps<"button">) => (
    <SidebarTrigger {...props} className={cn(className, BUTTON, "bg-transparent")} />
  ),
  collapseTrigger: ({ className, ...props }: ComponentProps<"button">) => (
    <SidebarCollapseTrigger {...props} className={cn(className, BUTTON, "bg-transparent")} />
  ),
  useSidebar,
};
