import { BrowserWindow, type Session, shell } from "electron";
import { join } from "node:path";

/** The colors of the page before it is there, so that nothing flashes: `--background` in light and dark. */
const background = (dark: boolean) => (dark ? "#1b2a37" : "#f3eee3");

/** Shows what starts, and what has gone wrong. */
export function startWindowOpen(dark: boolean): BrowserWindow {
  const window = new BrowserWindow({
    width: 480,
    height: 440,
    resizable: false,
    maximizable: false,
    fullscreenable: false,
    titleBarStyle: "hiddenInset",
    backgroundColor: background(dark),
    show: false,
    webPreferences: { preload: join(import.meta.dirname, "../preload/index.cjs") },
  });
  window.once("ready-to-show", () => window.show());
  const vite = process.env["ELECTRON_RENDERER_URL"];
  void (vite ? window.loadURL(vite) : window.loadFile(join(import.meta.dirname, "../renderer/index.html")));
  return window;
}

/** The Studio is a web page like any other one: it gets nothing of Electron. */
export function studioWindowOpen(address: string, dark: boolean): BrowserWindow {
  const window = new BrowserWindow({
    width: 1440,
    height: 900,
    minWidth: 800,
    minHeight: 600,
    backgroundColor: background(dark),
    show: false,
  });
  window.once("ready-to-show", () => window.show());
  void window.loadURL(address);
  return window;
}

/** Keep the windows on the Studio, and open everything else in the browser. */
export function linksGuard(window: BrowserWindow, address: () => string): void {
  const own = (url: string) => URL.canParse(url) && new URL(url).origin === address();
  window.webContents.setWindowOpenHandler(({ url }) => {
    if (own(url)) return { action: "allow" };
    linkOpen(url);
    return { action: "deny" };
  });
  window.webContents.on("will-navigate", (event) => {
    if (own(event.url)) return;
    event.preventDefault();
    linkOpen(event.url);
  });
}

export function linkOpen(url: string): void {
  // Other schemes could start any program of this computer.
  if (URL.canParse(url) && ["http:", "https:", "mailto:"].includes(new URL(url).protocol)) void shell.openExternal(url);
}

/** Electron allows a page everything by default. The Studio copies, pastes and fills the screen. */
export function permissionsLimit(session: Session, address: () => string): void {
  const allowed = new Set(["clipboard-read", "clipboard-sanitized-write", "fullscreen"]);
  const own = (url: string) => URL.canParse(url) && new URL(url).origin === address();
  session.setPermissionRequestHandler((_contents, permission, answer, details) =>
    answer(allowed.has(permission) && own(details.requestingUrl)),
  );
  session.setPermissionCheckHandler((_contents, permission, origin) => allowed.has(permission) && own(origin));
}
