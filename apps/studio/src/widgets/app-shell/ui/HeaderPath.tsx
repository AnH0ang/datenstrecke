import { ChevronRightIcon } from "lucide-react";
import type { ReactNode } from "react";
import { createPortal } from "react-dom";

import { usePlace } from "../model/place";

export const PATH_ID = "header-path";

/** The arrow between two parts of the path in the header. */
export const PathArrow = () => <ChevronRightIcon className="size-3.5 shrink-0 text-muted-foreground" aria-hidden />;

/** Puts a choice of a page at the end of the path in the header, such as which flow is open. */
export function HeaderPath({ children }: { children: ReactNode }) {
  const place = usePlace(PATH_ID);
  return place
    ? createPortal(
        <>
          <PathArrow />
          {children}
        </>,
        place,
      )
    : null;
}
