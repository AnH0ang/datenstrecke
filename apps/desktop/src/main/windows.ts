import { t } from "@lingui/core/macro";
import {
  BrowserWindow,
  dialog,
  type IpcMainEvent,
  Menu,
  nativeTheme,
  session,
  type Session,
  shell,
  type WebContents,
} from "electron";
import { join } from "node:path";

/** The colors of the page before it is there, so that nothing flashes: `--background` in light and dark. */
const background = () => (nativeTheme.shouldUseDarkColors ? "#1b2a37" : "#f3eee3");

/** Where somebody chooses a server. */
export function connectWindowOpen(): BrowserWindow {
  const window = new BrowserWindow({
    width: 480,
    height: 640,
    resizable: false,
    maximizable: false,
    fullscreenable: false,
    titleBarStyle: "hiddenInset",
    backgroundColor: background(),
    show: false,
    webPreferences: { preload: join(import.meta.dirname, "../preload/connect.cjs") },
  });
  window.once("ready-to-show", () => window.show());
  const vite = process.env["ELECTRON_RENDERER_URL"];
  void (vite ? window.loadURL(vite) : window.loadFile(join(import.meta.dirname, "../renderer/index.html")));
  return window;
}

/**
 * What a server keeps in the app: the sign-in, the appearance and the files of the Studio. Each one has a store of its
 * own, because cookies do not know ports. Two servers on this computer would sign each other out.
 */
export function serverSession(server: string): Session {
  // The name becomes a folder, and a slash in it would make several.
  const found = session.fromPartition(`persist:${server.replace("://", "-")}`);
  // Electron allows a page everything by default. The Studio copies, pastes and fills the screen. Its windows show no
  // other site, and a frame in them gets from the Studio what it may do.
  const allowed = new Set(["clipboard-read", "clipboard-sanitized-write", "fullscreen"]);
  found.setPermissionRequestHandler((_contents, permission, answer) => answer(allowed.has(permission)));
  found.setPermissionCheckHandler((_contents, permission) => allowed.has(permission));
  return found;
}

/**
 * The Studio is a web page like any other one: it reaches neither Node.js nor the files of the computer, only what
 * `preload/studio.ts` offers.
 */
export function studioWindowOpen(address: string, onFailure: (message: string) => void): BrowserWindow {
  const server = new URL(address).origin;
  const window = new BrowserWindow({
    width: 1440,
    height: 900,
    minWidth: 800,
    minHeight: 600,
    // Electron remembers the size and the place under this name.
    name: server,
    windowStatePersistence: true,
    backgroundColor: background(),
    show: false,
    webPreferences: { session: serverSession(server), preload: join(import.meta.dirname, "../preload/studio.cjs") },
  });
  window.once("ready-to-show", () => window.show());
  window.webContents.on("did-fail-load", (_event, code, message, _url, isMainFrame) => {
    const aborted = code === -3; // another page was opened before this one was there
    if (isMainFrame && !aborted) onFailure(message);
  });
  studioKeep(window, server);
  void window.loadURL(address).catch(() => {}); // did-fail-load tells more
  return window;
}

/** The server of each page that the app shows. */
const pages = new WeakMap<WebContents, string>();

/** Whose Studio asks for something. A frame in it, such as a notebook, may ask for nothing. */
export function serverOf({ sender, senderFrame }: IpcMainEvent): string | null {
  const server = pages.get(sender);
  return server && senderFrame === sender.mainFrame && senderFrame.origin === server ? server : null;
}

/** Keep a window on its server, also one that the Studio has opened, such as for MLflow. */
function studioKeep(window: BrowserWindow, server: string): void {
  const contents = window.webContents;
  pages.set(contents, server);
  const own = (url: string) => URL.canParse(url) && new URL(url).origin === server;
  contents.setWindowOpenHandler(({ url }) => {
    if (own(url)) return { action: "allow" };
    linkOpen(url);
    return { action: "deny" };
  });
  contents.on("did-create-window", (child) => studioKeep(child, server));
  const leave = (event: Electron.Event<{ url: string }>) => {
    if (own(event.url) && !providerStarts(event.url)) return;
    event.preventDefault();
    if (providerStarts(event.url)) providerRefuse(window);
    else linkOpen(event.url);
  };
  contents.on("will-navigate", leave);
  contents.on("will-redirect", leave);
  // The window has no address bar, so its title says where it is.
  window.on("page-title-updated", (event, title) => {
    event.preventDefault();
    window.setTitle(`${title} · ${new URL(server).host}`);
  });
  contents.on("will-prevent-unload", (event) => {
    if (leaveAsk(window)) event.preventDefault();
  });
  contents.on("context-menu", (_event, { isEditable, selectionText }) =>
    textMenuOpen(contents, isEditable, selectionText),
  );
}

/** The way to a provider such as Google, which refuses this window. Only the Studio of an older server goes there. */
const providerStarts = (url: string) => new URL(url).pathname.startsWith("/accounts/");

function providerRefuse(window: BrowserWindow): void {
  void dialog.showMessageBox(window, {
    message: t`This server is too old for signing in that way in the app`,
    detail: t`Sign in with your e-mail address and a password, or ask for an update of the server.`,
  });
}

/** A browser asks this by itself before unsaved changes are lost. Electron would only refuse to close the window. */
function leaveAsk(window: BrowserWindow): boolean {
  const chosen = dialog.showMessageBoxSync(window, {
    message: t`Leave without saving?`,
    detail: t`Your changes are lost.`,
    buttons: [t`Leave`, t`Stay`],
    defaultId: 1,
    cancelId: 1,
  });
  return chosen === 0;
}

/** Electron brings no menu for a right click. What the Studio opens itself never gets here. */
function textMenuOpen(contents: WebContents, isEditable: boolean, selected: string): void {
  if (!isEditable && !selected.trim()) return;
  const menu = Menu.buildFromTemplate([
    ...(isEditable ? [{ role: "cut" } as const] : []),
    { role: "copy" },
    ...(isEditable ? [{ role: "paste" } as const] : []),
  ]);
  menu.popup({ window: BrowserWindow.fromWebContents(contents) ?? undefined });
}

export function linkOpen(url: string): void {
  // Other schemes could start any program of this computer.
  if (URL.canParse(url) && ["http:", "https:", "mailto:"].includes(new URL(url).protocol)) void shell.openExternal(url);
}
