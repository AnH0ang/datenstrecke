import { t } from "@lingui/core/macro";
import { useBlocker } from "@tanstack/react-router";
import { useState } from "react";

import { Confirm } from "./Confirm";

/** The part of an address that says whether edits survive there. */
type Place = { pathname: string; params: { project?: string }; search: { env?: string; edit?: boolean } };

type Props = {
  unsaved: boolean;
  /** Says what a navigation to `next` discards. Nothing when the edits survive it. */
  warning: (next: Place, current: Place) => string | false;
  action?: string;
  onDiscard?: () => void;
};

/**
 * Asks before a navigation that loses unsaved edits. The browser asks when the tab is closed or loaded again.
 * A navigation right after a save or a deletion needs `ignoreBlocker`, because this does not know of it yet.
 */
export function UnsavedGuard({ unsaved, warning, action = t`Discard and leave`, onDiscard }: Props) {
  const [text, setText] = useState("");
  const { status, proceed, reset } = useBlocker({
    disabled: !unsaved,
    shouldBlockFn: ({ next, current }) => {
      const lost = warning(next as Place, current as Place);
      if (lost) setText(lost);
      return Boolean(lost);
    },
    withResolver: true,
  });
  return (
    <Confirm
      open={status === "blocked"}
      onOpenChange={() => reset?.()}
      title={t`Leave the unsaved changes behind?`}
      description={text}
      action={action}
      destructive
      onConfirm={() => {
        onDiscard?.();
        proceed?.();
      }}
    />
  );
}
