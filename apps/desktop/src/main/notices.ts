import { Notification } from "electron";

import type { Notice } from "../shared/studio.ts";

/** Those that somebody can still click. Without a reference to it, a notification stops listening. */
const shown = new Set<Notification>();

/** Show a notification of the Mac. Those of one server stand together, and one about the same page replaces the last. */
export function noticeShow(server: string, { title, body, to }: Notice, onClick: () => void): void {
  const notice = new Notification({ id: `${server}${to}`, groupId: server, title, body });
  shown.add(notice);
  notice.once("close", () => shown.delete(notice));
  notice.once("click", () => {
    shown.delete(notice);
    onClick();
  });
  notice.show();
}
