import { shell } from "electron";

/** Open an address in the browser of the computer. Other schemes could start any program there. */
export function linkOpen(url: string): void {
  if (URL.canParse(url) && ["http:", "https:", "mailto:"].includes(new URL(url).protocol)) void shell.openExternal(url);
}
