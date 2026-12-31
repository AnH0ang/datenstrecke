import { app, BrowserWindow, ipcMain, nativeTheme, session, shell } from "electron";
import { join } from "node:path";

import { menuSet } from "./menu.ts";
import { signIn } from "./sign-in.ts";
import { type Programs, Stack } from "./stack.ts";
import { linksGuard, permissionsLimit, startWindowOpen, studioWindowOpen } from "./windows.ts";

/** A packaged app brings its programs along. In development they come from mise, and the server is the checkout. */
function programsFind(): Programs {
  const packaged = app.isPackaged;
  const home = (name: string) => {
    if (packaged) return join(process.resourcesPath, name);
    const folder = process.env[`${name.toUpperCase()}_HOME`];
    if (!folder) throw new Error("Start the app with `just desktop`, which knows where its programs are");
    return folder;
  };
  return {
    caddy: join(home("caddy"), "caddy"),
    caddyfile: packaged ? join(process.resourcesPath, "Caddyfile") : join(app.getAppPath(), "resources", "Caddyfile"),
    postgres: join(home("postgres"), "bin"),
    temporal: join(home("temporal"), "temporal"),
    uv: home("uv"),
    server: packaged ? join(process.resourcesPath, "server") : join(app.getAppPath(), "..", ".."),
    checkout: !packaged,
  };
}

// Development gets a folder of its own, so that it never changes the database of the app that is installed.
if (!app.isPackaged && !app.commandLine.hasSwitch("user-data-dir")) {
  app.setPath("userData", join(app.getPath("appData"), "datenstrecke-development"));
}
const data = join(app.getPath("userData"), "stack");
const logs = join(data, "logs");

let startWindow: BrowserWindow | null = null;
let studio: { address: string; email: string; password: string } | null = null;
let stopped = false;

const stack = new Stack(programsFind(), data, logs, (progress) => {
  // Something that ran has ended. The Studio cannot work without it.
  if (progress.status === "failed") {
    studio = null;
    startWindowShow();
  }
  startWindow?.webContents.send("progress", progress);
});

function startWindowShow(): void {
  if (startWindow) return startWindow.show();
  startWindow = startWindowOpen(nativeTheme.shouldUseDarkColors);
  startWindow.once("closed", () => (startWindow = null));
}

async function studioShow(): Promise<void> {
  if (!studio) return;
  const { address } = studio;
  await signIn(session.defaultSession, studio);
  const window = studioWindowOpen(address, nativeTheme.shouldUseDarkColors);
  window.once("show", () => startWindow?.close());
  // Nobody knows the password of the account, so whoever signs out or stays away for weeks comes back in at once.
  window.webContents.on("did-navigate-in-page", (_event, url) => void signInAgain(window, url));
  window.webContents.on("did-navigate", (_event, url) => void signInAgain(window, url));
}

async function signInAgain(window: BrowserWindow, url: string): Promise<void> {
  if (!studio || new URL(url).pathname !== "/sign-in") return;
  if (await signIn(session.defaultSession, studio)) await window.loadURL(studio.address);
}

async function open(): Promise<void> {
  startWindowShow();
  studio = await stack.start();
  await studioShow();
}

/** After a failure: stop what is left, and start from the beginning. */
async function retry(): Promise<void> {
  if (stack.progress.status !== "failed") return;
  for (const window of BrowserWindow.getAllWindows()) if (window !== startWindow) window.destroy();
  await stack.stop();
  await open();
}

if (app.requestSingleInstanceLock()) {
  app.on("second-instance", () => (BrowserWindow.getAllWindows()[0] ? app.focus({ steal: true }) : void studioShow()));
  app.on("browser-window-created", (_event, window) => linksGuard(window, () => studio?.address ?? ""));
  // Builds and triggers go on without a window, as macOS does it. Only Quit ends them.
  app.on("window-all-closed", () => {});
  app.on("activate", () => {
    if (BrowserWindow.getAllWindows().length > 0) return;
    if (studio) void studioShow();
    else startWindowShow();
  });
  app.on("before-quit", (event) => {
    if (stopped) return;
    event.preventDefault();
    if (stack.progress.status === "stopping") return;
    for (const window of BrowserWindow.getAllWindows()) if (window !== startWindow) window.destroy();
    startWindowShow();
    void stack.stop().finally(() => {
      stopped = true;
      app.quit();
    });
  });
  ipcMain.handle("progress", () => stack.progress);
  ipcMain.on("retry", () => void retry());
  ipcMain.on("logs", () => void shell.openPath(logs));
  void app.whenReady().then(() => {
    menuSet({ data, logs });
    permissionsLimit(session.defaultSession, () => studio?.address ?? "");
    return open();
  });
} else {
  app.quit();
}
