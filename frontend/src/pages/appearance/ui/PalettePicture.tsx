import { cn } from "cn";

import type { Appearance } from "@/shared/lib/appearance";

/** A palette in its light and in its dark half. */
export const PalettePicture = ({ palette }: { palette: Appearance["palette"] }) => (
  <span className="flex h-full">
    {[false, true].map((dark) => (
      <span
        key={String(dark)}
        data-palette={palette}
        className={cn("flex flex-1 bg-background text-foreground", dark && "dark")}
      >
        <span className="w-2.5 border-r bg-sidebar" />
        <span className="flex flex-1 flex-col justify-between p-2">
          <span className="text-base leading-none font-bold">Aa</span>
          <span className="flex gap-1">
            <span className="size-3.5 rounded-full border bg-main" />
            <span className="size-3.5 rounded-full border bg-card" />
            <span className="size-3.5 rounded-full border bg-secondary" />
          </span>
        </span>
      </span>
    ))}
  </span>
);
