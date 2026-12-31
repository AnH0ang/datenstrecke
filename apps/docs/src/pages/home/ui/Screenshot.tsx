import { cn } from "cn";

import type { Crop } from "../model/crop";

type ScreenshotProps = { src: string; alt: string; crop?: Crop; className?: string; first?: boolean };

const WHOLE: Crop = { left: 0, top: 0, width: 1 };
const share = (value: number) => `${(value * 100).toFixed(2)}%`;

/** A part of a screenshot, so that it is large enough to read. The frame gives the height. */
export function Screenshot({ src, alt, crop = WHOLE, className, first = false }: ScreenshotProps) {
  return (
    <div className={cn("overflow-hidden rounded-lg border bg-background", className)}>
      <img
        src={src}
        alt={alt}
        width={2680}
        height={1840}
        loading={first ? "eager" : "lazy"}
        fetchPriority={first ? "high" : "auto"}
        decoding="async"
        className="h-auto max-w-none min-w-lg"
        style={{ width: share(1 / crop.width), transform: `translate(-${share(crop.left)}, -${share(crop.top)})` }}
      />
    </div>
  );
}
