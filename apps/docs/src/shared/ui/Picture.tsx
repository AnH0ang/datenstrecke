import { cn } from "cn";
import { ImageZoom, type ImageZoomProps } from "fumadocs-ui/components/image-zoom";
import type { CSSProperties, ReactNode } from "react";

type PictureProps = { mode: "light" | "dark"; ratio: string; children: ReactNode };

/** A screenshot that shows in one mode only. Its space is there before it is loaded, so that the page does not jump. */
export const Picture = ({ mode, ratio, children }: PictureProps) => (
  <span
    className={cn("*:w-full", mode === "dark" ? "hidden dark:block" : "block dark:hidden")}
    style={{ "--ratio": ratio } as CSSProperties}
  >
    {children}
  </span>
);

/** The browser does not load a lazy picture that is hidden, so nobody gets the ones of the other mode. */
export const PictureFile = (props: ImageZoomProps) => (
  <ImageZoom {...props} loading="lazy" className="aspect-(--ratio) w-full rounded-lg border shadow-md" />
);
