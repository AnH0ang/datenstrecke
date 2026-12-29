import { type ReactNode, useEffect, useState } from "react";
import { createPortal } from "react-dom";

export const ACTIONS_ID = "header-actions";

/** Puts the actions of a page into the header of the shell. */
export function HeaderActions({ children }: { children: ReactNode }) {
  const [place, setPlace] = useState<HTMLElement | null>(null);
  useEffect(() => setPlace(document.getElementById(ACTIONS_ID)), []);
  return place ? createPortal(children, place) : null;
}
