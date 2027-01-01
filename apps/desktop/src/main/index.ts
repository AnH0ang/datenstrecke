import { t } from "@lingui/core/macro";
import { app, BrowserWindow, dialog, ipcMain, net } from "electron";
import { join } from "node:path";

import type { Connect } from "../shared/connect.ts";
import { languageLoad } from "../shared/language.ts";
import type { Command, Notice } from "../shared/studio.ts";
import { addressRead } from "./address.ts";
import { BrowserSignIn } from "./browser-sign-in.ts";
import { networkTrouble, serverCheck } from "./check.ts";
import { connectWindowOpen } from "./connect-window.ts";
import { linkOpen } from "./links.ts";
import { type Front, menuSet } from "./menu.ts";
import { noticeShow } from "./notices.ts";
import { serverSession } from "./server-session.ts";
import { Servers } from "./servers.ts";
import { pageOf, serverOf, studioWindowOpen } from "./studio-window.ts";

// Development gets a folder of its own, so that it never changes what the installed app knows.
if (!app.isPackaged && !app.commandLine.hasSwitch("user-data-dir")) {
  app.setPath("userData", join(app.getPath("appData"), "datenstrecke-development"));
}

const servers = new Servers(join(app.getPath("userData"), "servers.json"));
const studios = new Map<string, BrowserWindow>();
/** The servers whose Studio draws the bar of the window, and knows the commands of the menus. */
const modern = new Set<string>();
/** How many things wait in the inbox of each server that is open. */
const waiting = new Map<string, number>();
const signIn = new BrowserSignIn();
let connectWindow: BrowserWindow | null = null;
let state: Connect = { servers: servers.list, open: [], opening: null, problem: null };

function stateSet(changes: Partial<Connect> = {}): void {
  state = { ...state, ...changes, servers: servers.list, open: [...studios.keys()] };
  connectWindow?.webContents.send("state", state);
  menuUpdate();
}

/** The menus and the Dock name the servers, and work on the window in front. */
function menuUpdate(): void {
  menuSet({ servers: servers.list, front: frontFind(), onOpen: (server) => void open(server), onConnect: connectShow });
}

function frontFind(): Front | null {
  const contents = BrowserWindow.getFocusedWindow()?.webContents;
  const page = contents && pageOf(contents);
  if (!page) return null;
  const { server, studio } = page;
  const listens = studio && modern.has(server);
  const command = (chosen: Command) => {
    if (listens) contents.send("command", chosen);
    else if (typeof chosen === "object") void contents.loadURL(`${server}${chosen.go}`);
  };
  return { server, contents, listens, command };
}

/** Let the Studio of a server do something, in the window that is open or in a new one. */
function commandSend(server: string, command: Command): void {
  const window = studios.get(server);
  if (window && modern.has(server)) {
    window.show();
    window.webContents.send("command", command);
  } else if (typeof command === "object") {
    studioShow(server, `${server}${command.go}`);
  }
}

function waitingSet(server: string, count: number): void {
  waiting.set(server, count);
  app.setBadgeCount([...waiting.values()].reduce((sum, each) => sum + each, 0));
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
    const { trouble, titleBar } = await serverCheck(server, (url, init) => net.fetch(url, init));
    if (titleBar) modern.add(server);
    else modern.delete(server);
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
  const window = studioWindowOpen(address, {
    titleBar: modern.has(server),
    onFailure: (message) => {
      window.destroy();
      stateSet({ problem: { address: server, ...networkTrouble(message) } });
      connectShow();
    },
  });
  studios.set(server, window);
  window.once("show", () => connectWindow?.close());
  // A page that is new has not counted yet, and the one to sign in never does.
  window.webContents.on("did-navigate", () => waitingSet(server, 0));
  window.once("closed", () => {
    studios.delete(server);
    waitingSet(server, 0);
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
  studioShow(server, addressIn(server, to));
  app.focus({ steal: true });
}

/** The address of a page. It comes from the Studio, which could name another site. */
function addressIn(server: string, to: string): string {
  const address = URL.canParse(to, server) ? new URL(to, server) : new URL(server);
  return address.origin === server ? address.href : server;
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
  app.on("browser-window-focus", menuUpdate);
  app.on("browser-window-blur", menuUpdate);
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
  ipcMain.on("waiting", (event, count: number) => {
    const server = serverOf(event);
    if (server) waitingSet(server, Math.max(0, Math.trunc(Number(count) || 0)));
  });
  ipcMain.on("notify", (event, notice: Notice) => {
    const server = serverOf(event);
    if (!server) return;
    const to = addressIn(server, notice.to).slice(server.length);
    noticeShow(server, { title: String(notice.title), body: String(notice.body), to }, () => {
      commandSend(server, { go: to });
      app.focus({ steal: true });
    });
  });
  if (app.isPackaged) app.setAsDefaultProtocolClient("datenstrecke");
  app.on("open-url", (event, link) => {
    event.preventDefault();
    void signInEnd(link);
  });
  app.setAboutPanelOptions({
    applicationName: "datenstrecke",
    applicationVersion: app.getVersion(),
    copyright: "An Hoang and contributors, Apache-2.0",
  });
  void app.whenReady().then(async () => {
    // The packaged app has its icon. Without one, the Dock shows the one of Electron.
    if (!app.isPackaged) app.dock?.setIcon(join(import.meta.dirname, "../../resources/icon.png"));
    await languageLoad(app.getPreferredSystemLanguages());
    menuUpdate();
    start();
  });
} else {
  app.quit();
}
