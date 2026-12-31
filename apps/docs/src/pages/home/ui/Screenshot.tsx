import { cn } from "cn";

import type { Crop, Picture } from "../model/picture";

type ScreenshotProps = { picture: Picture; alt: string; crop?: Crop; className?: string; first?: boolean };

const WHOLE: Crop = { left: 0, top: 0, width: 1 };
const share = (value: number) => `${(value * 100).toFixed(2)}%`;

/** A part of a screenshot, so that it is large enough to read. The frame gives the height. */
export function Screenshot({ picture, alt, crop = WHOLE, className, first = false }: ScreenshotProps) {
  return (
    <div className={cn("overflow-hidden rounded-lg border bg-background", className)}>
      {/* The style sheet hides the one of the other mode, and the browser does not load a lazy picture that is hidden. */}
      {(["light", "dark"] as const).map((mode) => (
        <img
          key={mode}
          src={picture[mode]}
          alt={alt}
          width={2680}
          height={1840}
          loading="lazy"
          fetchPriority={first ? "high" : "auto"}
          decoding="async"
          className={cn("h-auto max-w-none min-w-lg", mode === "dark" ? "hidden dark:block" : "dark:hidden")}
          style={{ width: share(1 / crop.width), transform: `translate(-${share(crop.left)}, -${share(crop.top)})` }}
        />
      ))}
    </div>
  );
}
