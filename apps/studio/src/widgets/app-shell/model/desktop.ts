import { plural, t } from "@lingui/core/macro";
import { useNavigate } from "@tanstack/react-router";
import { useEffect, useRef } from "react";

import { useCommandRegistry } from "@/shared/lib/commands";

/** Does what somebody chooses in the menus of the desktop app. */
export function useDesktopCommands(sidebarToggle: () => void) {
  const navigate = useNavigate();
  const latest = useRef(sidebarToggle);
  latest.current = sidebarToggle;
  useEffect(
    () =>
      window.desktop?.onCommand((command) => {
        if (command === "find") useCommandRegistry.getState().setOpen(true);
        else if (command === "sidebar") latest.current();
        else void navigate({ href: command.go });
      }),
    [navigate],
  );
}

/** Shows in the Dock how many things wait, and tells somebody who looks elsewhere when there are more of them. */
export function useDesktopInbox(count: number | undefined) {
  const before = useRef<number>(undefined);
  useEffect(() => {
    if (!window.desktop || count === undefined) return;
    window.desktop.waiting(count);
    if (before.current !== undefined && count > before.current && !document.hasFocus())
      window.desktop.notify({
        title: t`Inbox`,
        body: plural(count, { one: "# thing waits for you", other: "# things wait for you" }),
        to: "/inbox",
      });
    before.current = count;
  }, [count]);
}
