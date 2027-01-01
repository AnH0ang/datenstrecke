import { contextBridge, ipcRenderer } from "electron";

import type { Command, StudioBridge } from "../shared/studio.ts";

const bridge: StudioBridge = {
  titleBar: process.argv.includes("--title-bar"),
  signIn: (to) => ipcRenderer.send("sign-in", to),
  servers: () => ipcRenderer.send("servers"),
  onCommand: (listener) => {
    const listen = (_event: unknown, command: Command) => listener(command);
    ipcRenderer.on("command", listen);
    return () => ipcRenderer.off("command", listen);
  },
  notify: (notice) => ipcRenderer.send("notify", notice),
  waiting: (count) => ipcRenderer.send("waiting", count),
};

contextBridge.exposeInMainWorld("desktop", bridge);

ipcRenderer.on("full-screen", (_event, on: boolean) => {
  document.documentElement.toggleAttribute("data-full-screen", on);
});
