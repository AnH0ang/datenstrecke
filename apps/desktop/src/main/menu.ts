import { clipboard, Menu, type WebContents, webContents } from "electron";

import { linkOpen } from "./windows.ts";

/** What a browser has around its pages. All of it is in English, like the entries that Electron brings. */
export function menuSet(serversShow: () => void): void {
  const page = (act: (contents: WebContents) => void) => () => {
    const focused = webContents.getFocusedWebContents();
    if (focused) act(focused);
  };
  Menu.setApplicationMenu(
    Menu.buildFromTemplate([
      { role: "appMenu" },
      {
        label: "File",
        submenu: [
          { label: "Servers…", accelerator: "CmdOrCtrl+Shift+O", click: serversShow },
          { type: "separator" },
          { role: "close" },
        ],
      },
      { role: "editMenu" },
      { role: "viewMenu" },
      {
        label: "Go",
        submenu: [
          { label: "Back", accelerator: "CmdOrCtrl+[", click: page((shown) => shown.navigationHistory.goBack()) },
          { label: "Forward", accelerator: "CmdOrCtrl+]", click: page((shown) => shown.navigationHistory.goForward()) },
          { type: "separator" },
          { label: "Copy Address of This Page", click: page((shown) => clipboard.writeText(shown.getURL())) },
        ],
      },
      { role: "windowMenu" },
      {
        role: "help",
        submenu: [{ label: "Documentation", click: () => linkOpen("https://datenstrecke.com/docs") }],
      },
    ]),
  );
}
