import { useSyncExternalStore } from "react";

const subscribe = (listener: () => void) => {
  window.navigation.addEventListener("currententrychange", listener);
  return () => window.navigation.removeEventListener("currententrychange", listener);
};

/** Whether there is a page before and after this one. Only Chromium can tell, which the desktop app is made of. */
export const useSteps = () => ({
  back: useSyncExternalStore(subscribe, () => window.navigation.canGoBack),
  forward: useSyncExternalStore(subscribe, () => window.navigation.canGoForward),
});
