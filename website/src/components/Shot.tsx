import type { ComponentProps } from "react";

type Picture = { src: string; width: number; height: number };

type Props = Picture &
  Pick<ComponentProps<"img">, "alt" | "className" | "fetchPriority"> & {
    /** Another picture for a phone, where the first would be too small to read. */
    narrow?: Picture;
    frame?: string;
  };

/** A picture of the Studio, framed like a card of it. */
export function Shot({ narrow, frame = "", className = "", fetchPriority, ...image }: Props) {
  return (
    <picture className={`block overflow-hidden rounded-md border bg-background shadow-xl ${frame}`}>
      {narrow && <source media="(width < 40rem)" srcSet={narrow.src} width={narrow.width} height={narrow.height} />}
      <img
        {...image}
        alt={image.alt ?? ""}
        fetchPriority={fetchPriority}
        loading={fetchPriority === "high" ? "eager" : "lazy"}
        className={`w-full ${className}`}
      />
    </picture>
  );
}
