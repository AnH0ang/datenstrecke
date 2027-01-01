import { BrowserWindow } from "electron";
import { join } from "node:path";

import { background } from "./background.ts";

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
