import { useEffect, useState } from "react";

/** An element of the shell that a page puts something into, once it is there. */
export function usePlace(id: string) {
  const [place, setPlace] = useState<HTMLElement | null>(null);
  useEffect(() => setPlace(document.getElementById(id)), [id]);
  return place;
}
