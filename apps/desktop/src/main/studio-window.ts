import { t } from "@lingui/core/macro";
import {
  BrowserWindow,
  type BrowserWindowConstructorOptions,
  dialog,
  type IpcMainEvent,
  Menu,
  type WebContents,
} from "electron";
import { join } from "node:path";

import { background } from "./background.ts";
import { linkOpen } from "./links.ts";
import { serverSession } from "./server-session.ts";

/** What every window of the Studio has, also one that it opens itself. */
const studioOptions = (titleBar: boolean): BrowserWindowConstructorOptions => ({
  width: 1440,
  height: 900,
  minWidth: 800,
  minHeight: 600,
  backgroundColor: background(),
  // The Studio draws the bar at the top, and the buttons of the Mac stand in the middle of its height.
  ...(titleBar && { titleBarStyle: "hidden", trafficLightPosition: { x: 14, y: 12 } }),
  webPreferences: {
    preload: join(import.meta.dirname, "../preload/studio.cjs"),
    additionalArguments: titleBar ? ["--title-bar"] : [],
  },
});

/** Pages of the server that are no part of the Studio, and that know nothing of its bar. */
const guest = (url: string) => URL.canParse(url) && /^\/(admin|api|mlflow|temporal)(\/|$)/.test(new URL(url).pathname);

/**
 * The Studio is a web page like any other one: it reaches neither Node.js nor the files of the computer, only what
 * `preload/studio.ts` offers.
 */
export function studioWindowOpen(
  address: string,
  { titleBar, onFailure }: { titleBar: boolean; onFailure: (message: string) => void },
): BrowserWindow {
  const server = new URL(address).origin;
  const options = studioOptions(titleBar);
  const window = new BrowserWindow({
    ...options,
    // Electron remembers the size and the place under this name.
    name: server,
    windowStatePersistence: true,
    show: false,
    webPreferences: { ...options.webPreferences, session: serverSession(server) },
  });
  window.once("ready-to-show", () => window.show());
  window.webContents.on("did-fail-load", (_event, code, message, _url, isMainFrame) => {
    const aborted = code === -3; // another page was opened before this one was there
    if (isMainFrame && !aborted) onFailure(message);
  });
  studioKeep(window, server, titleBar);
  void window.loadURL(address).catch(() => {}); // did-fail-load tells more
  return window;
}

/** The server of each page that the app shows. */
const pages = new WeakMap<WebContents, string>();

/** The server that a window shows, and whether the page in it is the Studio. */
export function pageOf(contents: WebContents): { server: string; studio: boolean } | null {
  const server = pages.get(contents);
  return server ? { server, studio: !guest(contents.getURL()) } : null;
}

/** Whose Studio asks for something. A frame in it, such as a notebook, may ask for nothing. */
export function serverOf({ sender, senderFrame }: IpcMainEvent): string | null {
  const server = pages.get(sender);
  return server && senderFrame === sender.mainFrame && senderFrame.origin === server ? server : null;
}

/** Keep a window on its server, also one that the Studio has opened, such as for MLflow. */
function studioKeep(window: BrowserWindow, server: string, titleBar: boolean): void {
  const contents = window.webContents;
  pages.set(contents, server);
  const own = (url: string) => URL.canParse(url) && new URL(url).origin === server;
  contents.setWindowOpenHandler(({ url }) => {
    // Electron hands nothing of this on by itself. The other pages of the server get a plain window.
    if (own(url))
      return guest(url)
        ? { action: "allow" }
        : { action: "allow", overrideBrowserWindowOptions: studioOptions(titleBar) };
    linkOpen(url);
    return { action: "deny" };
  });
  contents.on("did-create-window", (child) => studioKeep(child, server, titleBar));
  const leave = (event: Electron.Event<{ url: string }>) => {
    if (own(event.url) && !providerStarts(event.url)) return;
    event.preventDefault();
    if (providerStarts(event.url)) providerRefuse(window);
    else linkOpen(event.url);
  };
  contents.on("will-navigate", leave);
  contents.on("will-redirect", leave);
  // The Mac hides its buttons in full screen, and the bar of the Studio needs no room for them then.
  const fullScreenTell = () => contents.send("full-screen", window.isFullScreen());
  window.on("enter-full-screen", fullScreenTell);
  window.on("leave-full-screen", fullScreenTell);
  contents.on("dom-ready", fullScreenTell);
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
