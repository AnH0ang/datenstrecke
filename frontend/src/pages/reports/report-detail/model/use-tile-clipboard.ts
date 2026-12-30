import { t } from "@lingui/core/macro";
import { useEffect, useRef } from "react";
import { toast } from "sonner";

import { itemCopy, itemsPaste, type ReportItem } from "@/entities/report";
import { shortcutKeys } from "@/shared/lib/commands";

/** Whether the keys belong to a field, a dialog or a marked text, and not to a tile. */
const isElsewhere = (target: EventTarget | null) =>
  (target instanceof Element && target.closest("input, textarea, [contenteditable], [role=dialog]") !== null) ||
  document.querySelector("[role=dialog]") !== null;

const told = () =>
  toast.success(t`Copied`, { description: t`Paste it into any report with ${shortcutKeys("mod+v").join("")}` });

/** Takes tiles to another report. They travel as the text that stands in the file, so an editor can take them too. */
export function useTileClipboard(selected: ReportItem | undefined, onPaste: (items: ReportItem[]) => void) {
  const latest = useRef({ selected, onPaste });
  latest.current = { selected, onPaste };
  useEffect(() => {
    const copy = (event: ClipboardEvent) => {
      const item = latest.current.selected;
      if (!item || isElsewhere(event.target) || document.getSelection()?.toString()) return;
      event.clipboardData?.setData("text/plain", itemCopy(item));
      event.preventDefault();
      told();
    };
    const paste = (event: ClipboardEvent) => {
      if (isElsewhere(event.target)) return;
      const items = itemsPaste(event.clipboardData?.getData("text/plain") ?? "");
      if (!items.length) return;
      event.preventDefault();
      latest.current.onPaste(items);
    };
    document.addEventListener("copy", copy);
    document.addEventListener("paste", paste);
    return () => {
      document.removeEventListener("copy", copy);
      document.removeEventListener("paste", paste);
    };
  }, []);
  return {
    copy: (item: ReportItem) =>
      navigator.clipboard
        .writeText(itemCopy(item))
        .then(told, () =>
          toast.error(t`The browser did not allow it. Choose the tile and press ${shortcutKeys("mod+c").join("")}`),
        ),
  };
}
