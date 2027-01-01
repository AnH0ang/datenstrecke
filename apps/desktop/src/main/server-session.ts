import { app, session, type Session } from "electron";

const sessions = new Map<string, Session>();

/**
 * What a server keeps in the app: the sign-in, the appearance and the files of the Studio. Each one has a store of its
 * own, because cookies do not know ports. Two servers on this computer would sign each other out.
 */
export function serverSession(server: string): Session {
  const known = sessions.get(server);
  if (known) return known;
  // The name becomes a folder, and a slash in it would make several.
  const made = session.fromPartition(`persist:${server.replace("://", "-")}`);
  sessions.set(server, made);
  // Electron allows a page everything by default. The Studio copies, pastes and fills the screen. Its windows show no
  // other site, and a frame in them gets from the Studio what it may do.
  const allowed = new Set(["clipboard-read", "clipboard-sanitized-write", "fullscreen"]);
  made.setPermissionRequestHandler((_contents, permission, answer) => answer(allowed.has(permission)));
  made.setPermissionCheckHandler((_contents, permission) => allowed.has(permission));
  // The folder with the file bounces in the Dock, as after a download in a browser.
  made.on("will-download", (_event, item) => {
    item.once("done", (_done, state) => {
      if (state === "completed") app.dock?.downloadFinished(item.getSavePath());
    });
  });
  return made;
}
