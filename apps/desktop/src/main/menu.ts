import { Menu, shell } from "electron";

import { linkOpen } from "./windows.ts";

export function menuSet({ data, logs }: { data: string; logs: string }): void {
  Menu.setApplicationMenu(
    Menu.buildFromTemplate([
      { role: "appMenu" },
      { role: "fileMenu" },
      { role: "editMenu" },
      { role: "viewMenu" },
      { role: "windowMenu" },
      {
        role: "help",
        submenu: [
          { label: "Documentation", click: () => linkOpen("https://datenstrecke.com/docs") },
          { type: "separator" },
          { label: "Show Logs", click: () => void shell.openPath(logs) },
          { label: "Show Data", click: () => void shell.openPath(data) },
        ],
      },
    ]),
  );
}
