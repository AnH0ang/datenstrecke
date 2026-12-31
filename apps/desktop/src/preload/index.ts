import { contextBridge, ipcRenderer } from "electron";

import type { Bridge, Progress } from "../shared/progress.ts";

const bridge: Bridge = {
  progress: () => ipcRenderer.invoke("progress") as Promise<Progress>,
  onProgress: (listener) => {
    const listen = (_event: unknown, progress: Progress) => listener(progress);
    ipcRenderer.on("progress", listen);
    return () => ipcRenderer.off("progress", listen);
  },
  retry: () => ipcRenderer.send("retry"),
  logs: () => ipcRenderer.send("logs"),
};

contextBridge.exposeInMainWorld("desktop", bridge);
