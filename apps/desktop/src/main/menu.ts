import { app, clipboard, Menu, type MenuItemConstructorOptions, nativeImage, ShareMenu } from "electron";

import type { Command } from "../shared/studio.ts";
import { linkOpen } from "./links.ts";

const DOCS = "https://datenstrecke.com/docs/";
const ISSUES = "https://github.com/AnH0ang/datenstrecke/issues";

/** The window in front, if it shows a Studio. */
export type Front = {
  server: string;
  contents: Electron.WebContents;
  /** Whether its Studio knows the commands. An older one only gets new addresses. */
  listens: boolean;
  command: (command: Command) => void;
};

type Props = { servers: string[]; front: Front | null; onOpen: (server: string) => void; onConnect: () => void };

/** An entry with one of the symbols that Apple draws. Other systems have none. */
const entry = (symbol: string, item: MenuItemConstructorOptions): MenuItemConstructorOptions =>
  process.platform === "darwin" ? { ...item, icon: nativeImage.createMenuSymbol(symbol) } : item;

const LINE = { type: "separator" } as const;

/** The servers, with a mark at the one in front. */
const serverEntries = ({ servers, front, onOpen, onConnect }: Props): MenuItemConstructorOptions[] => [
  ...servers.map((server, index): MenuItemConstructorOptions => ({
    label: new URL(server).host,
    type: "checkbox",
    checked: server === front?.server,
    ...(index < 9 && { accelerator: `CmdOrCtrl+${index + 1}` }),
    click: () => onOpen(server),
  })),
  ...(servers.length > 0 ? [LINE] : []),
  entry("plus", { label: "Connect to a Server…", accelerator: "CmdOrCtrl+Shift+O", click: onConnect }),
];

/** What a browser has around its pages, and the ways through the Studio. In English, like the entries of Electron. */
export function menuSet(props: Props): void {
  const { front } = props;
  const command = (chosen: Command) => ({
    enabled: front !== null && (front.listens || typeof chosen === "object"),
    click: () => front?.command(chosen),
  });
  const page = (act: (contents: Electron.WebContents) => void) => ({
    enabled: front !== null,
    click: () => front && act(front.contents),
  });
  Menu.setApplicationMenu(
    Menu.buildFromTemplate([
      {
        label: app.name,
        submenu: [
          { role: "about" },
          LINE,
          entry("gearshape", { label: "Settings…", accelerator: "CmdOrCtrl+,", ...command({ go: "/appearance" }) }),
          entry("person.crop.circle", { label: "Account…", ...command({ go: "/account" }) }),
          LINE,
          { role: "services" },
          LINE,
          { role: "hide" },
          { role: "hideOthers" },
          { role: "unhide" },
          LINE,
          { role: "quit" },
        ],
      },
      {
        label: "File",
        submenu: [
          entry("square.and.arrow.up", {
            label: "Share…",
            ...page((shown) => new ShareMenu({ urls: [shown.getURL()] }).popup()),
          }),
          entry("link", {
            label: "Copy Link",
            accelerator: "CmdOrCtrl+Shift+C",
            ...page((shown) => clipboard.writeText(shown.getURL())),
          }),
          entry("safari", { label: "Open in Browser", ...page((shown) => linkOpen(shown.getURL())) }),
          LINE,
          { role: "close" },
        ],
      },
      { role: "editMenu" },
      {
        label: "View",
        submenu: [
          entry("sidebar.left", { label: "Toggle Sidebar", accelerator: "CmdOrCtrl+B", ...command("sidebar") }),
          LINE,
          entry("arrow.clockwise", { label: "Reload", accelerator: "CmdOrCtrl+R", ...page((shown) => shown.reload()) }),
          LINE,
          { role: "resetZoom" },
          { role: "zoomIn" },
          { role: "zoomOut" },
          LINE,
          { role: "togglefullscreen" },
          LINE,
          { role: "toggleDevTools" },
        ],
      },
      {
        label: "Go",
        submenu: [
          entry("magnifyingglass", { label: "Find…", accelerator: "CmdOrCtrl+K", ...command("find") }),
          LINE,
          entry("chevron.backward", {
            label: "Back",
            accelerator: "CmdOrCtrl+[",
            ...page((shown) => shown.navigationHistory.goBack()),
          }),
          entry("chevron.forward", {
            label: "Forward",
            accelerator: "CmdOrCtrl+]",
            ...page((shown) => shown.navigationHistory.goForward()),
          }),
          LINE,
          entry("folder", { label: "Projects", accelerator: "CmdOrCtrl+Shift+P", ...command({ go: "/" }) }),
          entry("tray", { label: "Inbox", accelerator: "CmdOrCtrl+Shift+I", ...command({ go: "/inbox" }) }),
        ],
      },
      { label: "Servers", submenu: serverEntries(props) },
      { role: "windowMenu" },
      {
        role: "help",
        submenu: [
          entry("book", { label: "Documentation", click: () => linkOpen(DOCS) }),
          entry("megaphone", { label: "What's New", click: () => linkOpen(`${DOCS}reference/changelog/`) }),
          entry("ladybug", { label: "Report a Problem", click: () => linkOpen(ISSUES) }),
        ],
      },
    ]),
  );
  app.dock?.setMenu(Menu.buildFromTemplate(serverEntries(props)));
}
