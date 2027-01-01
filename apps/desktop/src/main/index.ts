import { t } from "@lingui/core/macro";
import { app, BrowserWindow, dialog, ipcMain, net } from "electron";
import { join } from "node:path";

import type { Connect } from "../shared/connect.ts";
import { languageLoad } from "../shared/language.ts";
import { addressRead } from "./address.ts";
import { BrowserSignIn } from "./browser-sign-in.ts";
import { networkTrouble, serverCheck } from "./check.ts";
import { menuSet } from "./menu.ts";
import { Servers } from "./servers.ts";
import { connectWindowOpen, linkOpen, serverOf, serverSession, studioWindowOpen } from "./windows.ts";

// Development gets a folder of its own, so that it never changes what the installed app knows.
if (!app.isPackaged && !app.commandLine.hasSwitch("user-data-dir")) {
  app.setPath("userData", join(app.getPath("appData"), "datenstrecke-development"));
}

const servers = new Servers(join(app.getPath("userData"), "servers.json"));
const studios = new Map<string, BrowserWindow>();
const signIn = new BrowserSignIn();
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

function studioShow(server: string, address = server): void {
  const open = studios.get(server);
  if (open) {
    if (address !== server) void open.loadURL(address);
    open.show();
    connectWindow?.close();
    return;
  }
  const window = studioWindowOpen(address, (message) => {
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

/** The browser came back with a link. Exchange the code in it for a session of the app. */
async function signInEnd(link: string): Promise<void> {
  const ticket = signIn.take(link);
  if (!ticket) return;
  const { server, to, code, verifier } = ticket;
  const answer = await serverSession(server)
    .fetch(`${server}/api/v1/session/redeem`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ code, verifier }),
    })
    .catch(() => null);
  if (!answer?.ok) {
    await dialog.showMessageBox({ message: t`You are not signed in`, detail: t`Start again in the app.` });
    return;
  }
  // The address comes from the page, which could name another site.
  const address = URL.canParse(to, server) ? new URL(to, server) : new URL(server);
  studioShow(server, address.origin === server ? address.href : server);
  app.focus({ steal: true });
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
  ipcMain.on("sign-in", (event, to: string) => {
    const server = serverOf(event);
    if (server) linkOpen(signIn.begin(server, to));
  });
  ipcMain.on("servers", (event) => serverOf(event) && connectShow());
  if (app.isPackaged) app.setAsDefaultProtocolClient("datenstrecke");
  app.on("open-url", (event, link) => {
    event.preventDefault();
    void signInEnd(link);
  });
  void app.whenReady().then(async () => {
    await languageLoad(app.getPreferredSystemLanguages());
    menuSet(connectShow);
    start();
  });
} else {
  app.quit();
}
