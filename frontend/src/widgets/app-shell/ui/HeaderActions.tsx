import { type ReactNode, useEffect, useState } from "react";
import { createPortal } from "react-dom";

export const ACTIONS_ID = "header-actions";

type Props = {
  children: ReactNode;
  /** Whether they get a line of their own where they do not fit beside the rest, for actions that cannot shrink. */
  wrap?: boolean;
};

/** Puts the actions of a page into the header of the shell. */
export function HeaderActions({ children, wrap = false }: Props) {
  const [place, setPlace] = useState<HTMLElement | null>(null);
  useEffect(() => setPlace(document.getElementById(ACTIONS_ID)), []);
  useEffect(() => {
    place?.toggleAttribute("data-wrap", wrap);
    return () => place?.removeAttribute("data-wrap");
  }, [place, wrap]);
  return place ? createPortal(children, place) : null;
}
