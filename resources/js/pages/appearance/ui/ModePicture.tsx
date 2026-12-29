import { cn } from "cn";

import { type Appearance, useAppearance } from "@/shared/lib/appearance";

/** The Studio in small: the sidebar, and a page with a card and a button. */
function Studio({ dark, className }: { dark: boolean; className?: string }) {
  const palette = useAppearance((state) => state.palette);
  return (
    <span data-palette={palette} className={cn("flex h-full w-full bg-background", dark && "dark", className)}>
      <span className="flex w-1/4 flex-col gap-1.5 border-r bg-sidebar p-2">
        <span className="h-1.5 rounded-full bg-main" />
        <span className="h-1.5 rounded-full bg-sidebar-foreground/40" />
        <span className="h-1.5 rounded-full bg-sidebar-foreground/40" />
      </span>
      <span className="flex flex-1 flex-col gap-1.5 p-2">
        <span className="h-1.5 w-1/2 rounded-full bg-foreground" />
        <span className="flex flex-1 items-end justify-end rounded-sm border bg-card p-1">
          <span className="h-2.5 w-6 rounded-xs border bg-main" />
        </span>
      </span>
    </span>
  );
}

export const ModePicture = ({ mode }: { mode: Appearance["mode"] }) =>
  mode === "system" ? (
    <span className="relative block h-full">
      <Studio dark={false} className="[clip-path:polygon(0_0,60%_0,40%_100%,0_100%)]" />
      <Studio
        dark
        className="absolute inset-y-0 -right-px left-0 w-auto [clip-path:polygon(60%_0,100%_0,100%_100%,40%_100%)]"
      />
    </span>
  ) : (
    <Studio dark={mode === "dark"} />
  );
