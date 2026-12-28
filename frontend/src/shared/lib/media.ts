import { useCallback, useSyncExternalStore } from "react";

/** A window without the room for two panes beside each other, such as the one of a phone. */
export const NARROW = "(max-width: 767px)";

/** Follows a media query, such as `(max-width: 1023px)`. */
export function useMedia(query: string): boolean {
  const subscribe = useCallback(
    (changed: () => void) => {
      const list = window.matchMedia(query);
      list.addEventListener("change", changed);
      return () => list.removeEventListener("change", changed);
    },
    [query],
  );
  return useSyncExternalStore(subscribe, () => window.matchMedia(query).matches);
}
