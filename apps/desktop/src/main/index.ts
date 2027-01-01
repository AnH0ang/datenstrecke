import { app, BrowserWindow, ipcMain, net } from "electron";
import { join } from "node:path";

import type { Connect } from "../shared/connect.ts";
import { languageLoad } from "../shared/language.ts";
import { addressRead } from "./address.ts";
import { networkTrouble, serverCheck } from "./check.ts";
import { menuSet } from "./menu.ts";
import { Servers } from "./servers.ts";
import { connectWindowOpen, serverSession, studioWindowOpen } from "./windows.ts";

// Development gets a folder of its own, so that it never changes what the installed app knows.
if (!app.isPackaged && !app.commandLine.hasSwitch("user-data-dir")) {
  app.setPath("userData", join(app.getPath("appData"), "datenstrecke-development"));
}

const servers = new Servers(join(app.getPath("userData"), "servers.json"));
const studios = new Map<string, BrowserWindow>();
let connectWindow: BrowserWindow | null = null;
let state: Connect = { servers: servers.list, open: [], opening: null, problem: null };

function stateSet(changes: Partial<Connect> = {}): void {
  state = { ...state, ...changes, servers: servers.list, open: [...studios.keys()] };
  connectWindow?.webContents.send("state", state);
}

function connectShow(): void {
  if (connectWindow) return connectWindow.show();
  connectWindow = connectWindowOpen();
  connectWindow.once("closed", () => (connectWindow = null));
}

/** Open the Studio of a server, or say in the connect window why that does not work. */
async function open(address: string): Promise<void> {
  if (state.opening) return;
  const read = addressRead(address);
  if ("problem" in read) return stateSet({ problem: { address, kind: read.problem, detail: "" } });
  const { server } = read;
  if (!studios.has(server)) {
    stateSet({ opening: server, problem: null });
    const trouble = await serverCheck(server, (url, init) => net.fetch(url, init));
    stateSet({ opening: null, problem: trouble && { address: server, ...trouble } });
    if (trouble) return connectShow();
  }
  servers.use(server);
  studioShow(server);
  stateSet({ problem: null });
}

function studioShow(server: string): void {
  const open = studios.get(server);
  if (open) {
    open.show();
    connectWindow?.close();
    return;
  }
  const window = studioWindowOpen(server, (message) => {
    window.destroy();
    stateSet({ problem: { address: server, ...networkTrouble(message) } });
    connectShow();
  });
  studios.set(server, window);
  window.once("show", () => connectWindow?.close());
  window.once("closed", () => {
    studios.delete(server);
    stateSet();
  });
}

async function remove(server: string): Promise<void> {
  // Its window could hold changes that nobody has saved.
  if (studios.has(server)) return;
  servers.remove(server);
  stateSet({ problem: null });
  await serverSession(server).clearStorageData();
}

/** Back to the server of the last time. The connect window shows up when that takes long, or does not work. */
function start(): void {
  const [last] = servers.list;
  if (!last) return connectShow();
  void open(last);
  setTimeout(() => state.opening && connectShow(), 700);
}

if (app.requestSingleInstanceLock()) {
  const windowsShow = () => (BrowserWindow.getAllWindows().length > 0 ? app.focus({ steal: true }) : start());
  app.on("second-instance", windowsShow);
  app.on("activate", windowsShow);
  app.on("window-all-closed", () => {
    // On a Mac, an app stays open without a window.
    if (process.platform !== "darwin") app.quit();
  });
  ipcMain.handle("state", () => state);
  ipcMain.on("open", (event, address: string) => {
    if (event.sender === connectWindow?.webContents) void open(address);
  });
  ipcMain.on("remove", (event, server: string) => {
    if (event.sender === connectWindow?.webContents) void remove(server);
  });
  void app.whenReady().then(async () => {
    await languageLoad(app.getPreferredSystemLanguages());
    menuSet(connectShow);
    start();
  });
} else {
  app.quit();
}
