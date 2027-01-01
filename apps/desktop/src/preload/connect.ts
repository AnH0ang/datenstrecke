import { contextBridge, ipcRenderer } from "electron";

import type { Connect, ConnectBridge } from "../shared/connect.ts";

const bridge: ConnectBridge = {
  state: () => ipcRenderer.invoke("state") as Promise<Connect>,
  onState: (listener) => {
    const listen = (_event: unknown, state: Connect) => listener(state);
    ipcRenderer.on("state", listen);
    return () => ipcRenderer.off("state", listen);
  },
  open: (address) => ipcRenderer.send("open", address),
  remove: (server) => ipcRenderer.send("remove", server),
};

contextBridge.exposeInMainWorld("connect", bridge);
