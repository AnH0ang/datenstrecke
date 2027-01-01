import { contextBridge, ipcRenderer } from "electron";

import type { StudioBridge } from "../shared/studio.ts";

const bridge: StudioBridge = {
  signIn: (to) => ipcRenderer.send("sign-in", to),
  servers: () => ipcRenderer.send("servers"),
};

contextBridge.exposeInMainWorld("desktop", bridge);
