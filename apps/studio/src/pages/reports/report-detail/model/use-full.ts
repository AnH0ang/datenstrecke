import { t } from "@lingui/core/macro";
import { useNavigate, useSearch } from "@tanstack/react-router";
import { useCallback, useEffect } from "react";

import { useCommands } from "@/shared/lib/commands";

import type { ReportSearch } from "./search";

/**
 * The report on the whole screen, without the frame of the Studio. The address says so, which is how a screen on the
 * wall opens it. A browser gives away its own bars only for a click or a key, so there the page fills the window.
 */
export function useFull() {
  const { edit, full: asked } = useSearch({ strict: false }) as ReportSearch;
  const full = Boolean(asked) && !edit;
  const navigate = useNavigate();
  const set = useCallback(
    (on: boolean) =>
      void navigate({
        to: ".",
        search: ({ full: _, ...rest }: ReportSearch) => (on ? { ...rest, full: true } : rest),
        replace: true,
      }),
    [navigate],
  );
  const open = () => {
    set(true);
    // A phone has no full screen for a page, and a browser can refuse it.
    if (document.fullscreenEnabled) document.documentElement.requestFullscreen().catch(() => undefined);
  };
  const leave = () => {
    set(false);
    if (document.fullscreenElement) void document.exitFullscreen();
  };
  useEffect(() => {
    if (!full) return;
    // On a full screen, Escape goes to the browser, and the page only hears of its end.
    const left = () => {
      if (!document.fullscreenElement) set(false);
    };
    document.addEventListener("fullscreenchange", left);
    return () => document.removeEventListener("fullscreenchange", left);
  }, [full, set]);
  useCommands([
    full
      ? { id: "report:leave", title: t`Leave full screen`, group: t`Report`, shortcut: "escape", run: leave }
      : {
          id: "report:full",
          title: t`Full screen`,
          group: t`Report`,
          shortcut: "f",
          keywords: ["present", "meeting", "wall", "kiosk"],
          disabled: edit ? t`Save or cancel the edits first` : undefined,
          run: open,
        },
  ]);
  return { full, open, leave };
}
